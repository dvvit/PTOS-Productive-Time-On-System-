from typing import List, Optional
from uuid import UUID
from datetime import datetime, date
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.base import BaseRepository
from app.models.score import ProductivityScore, DailyScoreSummary, MonthlyScoreSummary, ScoreType


class ScoreRepository(BaseRepository[ProductivityScore]):

    def __init__(self, session: AsyncSession):
        super().__init__(ProductivityScore, session)

    async def get_latest_score(
        self,
        employee_id: UUID,
        score_type: ScoreType = ScoreType.REALTIME
    ) -> Optional[ProductivityScore]:
        """Get the most recent score for an employee."""
        result = await self.session.execute(
            select(ProductivityScore).where(
                and_(
                    ProductivityScore.employee_id == employee_id,
                    ProductivityScore.score_type == score_type,
                )
            ).order_by(ProductivityScore.calculated_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()

    async def get_scores_in_range(
        self,
        employee_id: UUID,
        start: datetime,
        end: datetime,
        score_type: Optional[ScoreType] = None,
    ) -> List[ProductivityScore]:
        query = select(ProductivityScore).where(
            and_(
                ProductivityScore.employee_id == employee_id,
                ProductivityScore.calculated_at >= start,
                ProductivityScore.calculated_at <= end,
            )
        )
        if score_type:
            query = query.where(ProductivityScore.score_type == score_type)
        query = query.order_by(ProductivityScore.calculated_at.desc())
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_team_average_score(
        self,
        employee_ids: List[UUID],
        target_date: date,
    ) -> float:
        """Get average daily score for a list of employees on a given date."""
        result = await self.session.execute(
            select(func.avg(DailyScoreSummary.daily_score)).where(
                and_(
                    DailyScoreSummary.employee_id.in_(employee_ids),
                    DailyScoreSummary.date == target_date,
                )
            )
        )
        return float(result.scalar_one() or 0.0)


class DailyScoreRepository(BaseRepository[DailyScoreSummary]):

    def __init__(self, session: AsyncSession):
        super().__init__(DailyScoreSummary, session)

    async def get_by_employee_and_date(
        self, employee_id: UUID, target_date: date
    ) -> Optional[DailyScoreSummary]:
        result = await self.session.execute(
            select(DailyScoreSummary).where(
                and_(
                    DailyScoreSummary.employee_id == employee_id,
                    DailyScoreSummary.date == target_date,
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_employee_history(
        self,
        employee_id: UUID,
        days: int = 30,
    ) -> List[DailyScoreSummary]:
        from datetime import timedelta
        cutoff = date.today() - timedelta(days=days)
        result = await self.session.execute(
            select(DailyScoreSummary).where(
                and_(
                    DailyScoreSummary.employee_id == employee_id,
                    DailyScoreSummary.date >= cutoff,
                )
            ).order_by(DailyScoreSummary.date.desc())
        )
        return list(result.scalars().all())