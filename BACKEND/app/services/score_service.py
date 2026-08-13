from typing import Optional
from uuid import UUID
from datetime import datetime, date, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.activity_repo import ActivityRepository
from app.repositories.score_repo import ScoreRepository, DailyScoreRepository
from app.repositories.employee_repo import EmployeeRepository
from app.models.score import ScoreType, ProductivityScore, DailyScoreSummary
from app.models.activity import ActivityCategory
from app.core.config import settings
from app.core.logging import get_logger
import uuid as uuid_module

logger = get_logger(__name__)


class ScoringEngine:
    """
    Core productivity score calculation engine.
    
    Score Formula:
    ─────────────────────────────────────────────────────────────────
    Let:
      P = productive_seconds
      N = neutral_seconds
      U = unproductive_seconds
      I = idle_seconds
      T = total_tracked_seconds = P + N + U + I
    
    Raw score = (
        (P / T) * productive_weight        # Reward productive time
      + (N / T) * neutral_weight * 0.5     # Neutral time gets half credit
      - (U / T) * unproductive_weight      # Penalize unproductive time
      - (I / T) * idle_penalty_weight      # Penalize excessive idle
    ) * 100
    
    Clamped to [0, 100].
    ─────────────────────────────────────────────────────────────────
    
    Weights come from settings (configurable via environment variables).
    """

    @staticmethod
    def calculate_score(
        productive_seconds: int,
        neutral_seconds: int,
        unproductive_seconds: int,
        idle_seconds: int,
    ) -> float:
        total = productive_seconds + neutral_seconds + unproductive_seconds + idle_seconds

        if total == 0:
            return 0.0

        productive_ratio = productive_seconds / total
        neutral_ratio = neutral_seconds / total
        unproductive_ratio = unproductive_seconds / total
        idle_ratio = idle_seconds / total

        # Weights (normalized to 0-1)
        w_prod = settings.PRODUCTIVE_APP_WEIGHT / 100
        w_browser = settings.BROWSER_ACTIVITY_WEIGHT / 100
        w_idle = settings.IDLE_PENALTY_WEIGHT / 100

        score = (
            (productive_ratio * w_prod * 100)
            + (neutral_ratio * w_browser * 50)   # Neutral gets half credit
            - (unproductive_ratio * w_prod * 100) # Full penalty for unproductive
            - (idle_ratio * w_idle * 100)          # Penalty for idle
        )

        # Clamp to valid range
        return round(max(0.0, min(100.0, score)), 2)

    @staticmethod
    def get_score_label(score: float) -> str:
        if score >= 81:
            return "Excellent"
        elif score >= 61:
            return "Good"
        elif score >= 41:
            return "Moderate"
        elif score >= 21:
            return "Low"
        else:
            return "Very Low"


class ScoreService:
    """Orchestrates score calculation and storage."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.activity_repo = ActivityRepository(session)
        self.score_repo = ScoreRepository(session)
        self.daily_repo = DailyScoreRepository(session)
        self.employee_repo = EmployeeRepository(session)
        self.engine = ScoringEngine()

    async def calculate_realtime_score(self, employee_id: UUID) -> Optional[ProductivityScore]:
        """
        Calculate score for the last 4 hours (rolling window).
        Called by Celery whenever new activity arrives.
        """
        now = datetime.now(timezone.utc)
        window_start = now - timedelta(hours=4)

        totals = await self.activity_repo.get_category_totals_for_period(
            employee_id, window_start, now
        )

        productive = totals.get(ActivityCategory.PRODUCTIVE.value, 0)
        neutral = totals.get(ActivityCategory.NEUTRAL.value, 0)
        unproductive = totals.get(ActivityCategory.UNPRODUCTIVE.value, 0)
        idle = totals.get(ActivityCategory.IDLE.value, 0)
        total = productive + neutral + unproductive + idle

        score = self.engine.calculate_score(productive, neutral, unproductive, idle)

        score_record = ProductivityScore(
            id=uuid_module.uuid4(),
            employee_id=employee_id,
            score=score,
            score_type=ScoreType.REALTIME,
            calculated_at=now,
            period_start=window_start,
            period_end=now,
            productive_seconds=productive,
            neutral_seconds=neutral,
            unproductive_seconds=unproductive,
            idle_seconds=idle,
            total_tracked_seconds=total,
            breakdown={
                "label": ScoringEngine.get_score_label(score),
                "productive_pct": round((productive / total * 100) if total > 0 else 0, 2),
                "neutral_pct": round((neutral / total * 100) if total > 0 else 0, 2),
                "unproductive_pct": round((unproductive / total * 100) if total > 0 else 0, 2),
                "idle_pct": round((idle / total * 100) if total > 0 else 0, 2),
            }
        )

        self.session.add(score_record)
        await self.session.flush()
        await self.session.refresh(score_record)

        logger.info(
            "Realtime score calculated",
            employee_id=str(employee_id),
            score=score,
            label=ScoringEngine.get_score_label(score),
        )

        return score_record

    async def calculate_daily_score(
        self, employee_id: UUID, target_date: Optional[date] = None
    ) -> DailyScoreSummary:
        """
        Calculate and store the daily productivity summary.
        Called by Celery Beat at midnight for the previous day.
        Also called on-demand for historical recalculation.
        """
        if target_date is None:
            target_date = date.today()

        day_start = datetime.combine(target_date, datetime.min.time()).replace(
            tzinfo=timezone.utc
        )
        day_end = datetime.combine(target_date, datetime.max.time()).replace(
            tzinfo=timezone.utc
        )

        totals = await self.activity_repo.get_category_totals_for_period(
            employee_id, day_start, day_end
        )
        app_usage = await self.activity_repo.get_daily_app_usage(employee_id, target_date)

        productive = totals.get(ActivityCategory.PRODUCTIVE.value, 0)
        neutral = totals.get(ActivityCategory.NEUTRAL.value, 0)
        unproductive = totals.get(ActivityCategory.UNPRODUCTIVE.value, 0)
        idle = totals.get(ActivityCategory.IDLE.value, 0)
        total_active = productive + neutral + unproductive

        score = self.engine.calculate_score(productive, neutral, unproductive, idle)

        # Top 5 applications by time
        top_apps = {
            row["application_name"]: {
                "seconds": row["total_seconds"],
                "category": row["category"].value if row["category"] else "unknown",
            }
            for row in app_usage[:5]
            if row["application_name"]
        }

        # Upsert daily summary (insert or update if exists)
        existing = await self.daily_repo.get_by_employee_and_date(employee_id, target_date)

        if existing:
            existing.daily_score = score
            existing.total_active_seconds = total_active
            existing.productive_seconds = productive
            existing.neutral_seconds = neutral
            existing.unproductive_seconds = unproductive
            existing.idle_seconds = idle
            existing.top_applications = top_apps
            summary = existing
        else:
            summary = DailyScoreSummary(
                id=uuid_module.uuid4(),
                employee_id=employee_id,
                date=target_date,
                daily_score=score,
                total_active_seconds=total_active,
                productive_seconds=productive,
                neutral_seconds=neutral,
                unproductive_seconds=unproductive,
                idle_seconds=idle,
                top_applications=top_apps,
            )
            self.session.add(summary)

        await self.session.flush()
        await self.session.refresh(summary)

        logger.info(
            "Daily score calculated",
            employee_id=str(employee_id),
            date=str(target_date),
            score=score,
        )

        return summary