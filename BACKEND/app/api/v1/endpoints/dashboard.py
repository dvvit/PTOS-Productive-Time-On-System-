from uuid import UUID
from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from app.dependencies.db import get_db
from app.dependencies.auth import require_admin_or_manager
from app.models.user import User
from app.models.score import DailyScoreSummary
from app.models.employee import Employee, EmploymentStatus
from app.models.alert import Alert

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
async def get_dashboard_overview(
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    High-level stats for the manager dashboard.
    RESTRICTED: Admin and Manager only.

    Returns:
    - Total active employees
    - Average company-wide score today
    - Active (unresolved) alert count
    - Top 5 and bottom 5 performers today
    - 7-day company score trend
    """
    today = date.today()

    # ── Total active employees ────────────────────────────────────────
    emp_count_result = await db.execute(
        select(func.count(Employee.id)).where(
            Employee.status == EmploymentStatus.ACTIVE
        )
    )
    total_employees = emp_count_result.scalar_one()

    # ── Average score across all employees today ──────────────────────
    avg_result = await db.execute(
        select(func.avg(DailyScoreSummary.daily_score)).where(
            DailyScoreSummary.date == today
        )
    )
    avg_score_today = round(float(avg_result.scalar_one() or 0), 2)

    # ── Unresolved alert count ────────────────────────────────────────
    alert_count_result = await db.execute(
        select(func.count(Alert.id)).where(Alert.is_resolved == False)
    )
    active_alerts = alert_count_result.scalar_one()

    # ── Realtime active systems (active in last 5 minutes) ───────────
    from datetime import datetime, timezone, timedelta
    from app.models.activity import ActivityLog

    five_mins_ago = datetime.now(timezone.utc) - timedelta(minutes=5)
    active_systems_result = await db.execute(
        select(func.count(func.distinct(ActivityLog.employee_id))).where(
            ActivityLog.timestamp >= five_mins_ago
        )
    )
    active_systems = active_systems_result.scalar_one()
    offline_systems = max(0, total_employees - active_systems)

    # ── Top 5 performers today ────────────────────────────────────────
    top_result = await db.execute(
        select(DailyScoreSummary, Employee)
        .join(Employee, DailyScoreSummary.employee_id == Employee.id)
        .where(DailyScoreSummary.date == today)
        .order_by(DailyScoreSummary.daily_score.desc())
        .limit(5)
    )
    top_performers = [
        {
            "employee_id": str(row.DailyScoreSummary.employee_id),
            "name": row.Employee.full_name,
            "score": row.DailyScoreSummary.daily_score,
            "productive_hours": round(
                row.DailyScoreSummary.productive_seconds / 3600, 2
            ),
        }
        for row in top_result.all()
    ]

    # ── Bottom 5 performers today (only include those with scores > 0) ─
    bottom_result = await db.execute(
        select(DailyScoreSummary, Employee)
        .join(Employee, DailyScoreSummary.employee_id == Employee.id)
        .where(
            and_(
                DailyScoreSummary.date == today,
                DailyScoreSummary.daily_score > 0,
            )
        )
        .order_by(DailyScoreSummary.daily_score.asc())
        .limit(5)
    )
    bottom_performers = [
        {
            "employee_id": str(row.DailyScoreSummary.employee_id),
            "name": row.Employee.full_name,
            "score": row.DailyScoreSummary.daily_score,
            "productive_hours": round(
                row.DailyScoreSummary.productive_seconds / 3600, 2
            ),
        }
        for row in bottom_result.all()
    ]

    # ── 7-day company-wide average score trend ────────────────────────
    week_ago = today - timedelta(days=7)
    trend_result = await db.execute(
        select(
            DailyScoreSummary.date,
            func.avg(DailyScoreSummary.daily_score).label("avg_score"),
            func.count(DailyScoreSummary.employee_id).label("employees_tracked"),
        )
        .where(DailyScoreSummary.date >= week_ago)
        .group_by(DailyScoreSummary.date)
        .order_by(DailyScoreSummary.date)
    )
    score_trend = [
        {
            "date": str(row.date),
            "avg_score": round(float(row.avg_score), 2),
            "employees_tracked": row.employees_tracked,
        }
        for row in trend_result.all()
    ]

    return {
        "date": str(today),
        "total_employees": total_employees,
        "avg_score_today": avg_score_today,
        "active_alerts": active_alerts,
        "active_systems": active_systems,
        "offline_systems": offline_systems,
        "top_performers": top_performers,
        "bottom_performers": bottom_performers,
        "score_trend_7d": score_trend,
    }


@router.get("/team/{team_id}")
async def get_team_dashboard(
    team_id: UUID,   #UUID type — FastAPI validates and converts automatically
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Team-level productivity dashboard for a given date.
    RESTRICTED: Admin and Manager only.

    Returns each team member's score for today plus team average.
    team_id must be a valid UUID — FastAPI returns 422 automatically
    if a malformed value is passed instead of a 500 crash.
    """
    today = date.today()

    result = await db.execute(
        select(DailyScoreSummary, Employee)
        .join(Employee, DailyScoreSummary.employee_id == Employee.id)
        .where(
            and_(
                Employee.team_id == team_id,      #already UUID, no manual cast
                DailyScoreSummary.date == today,
            )
        )
        .order_by(DailyScoreSummary.daily_score.desc())
    )

    members = [
        {
            "employee_id": str(row.DailyScoreSummary.employee_id),
            "name": row.Employee.full_name,
            "department": row.Employee.department.value,
            "score": row.DailyScoreSummary.daily_score,
            "productive_hours": round(
                row.DailyScoreSummary.productive_seconds / 3600, 2
            ),
            "idle_hours": round(
                row.DailyScoreSummary.idle_seconds / 3600, 2
            ),
            "top_applications": row.DailyScoreSummary.top_applications,
        }
        for row in result.all()
    ]

    avg = sum(m["score"] for m in members) / len(members) if members else 0.0

    return {
        "team_id": str(team_id),
        "date": str(today),
        "team_average_score": round(avg, 2),
        "member_count": len(members),
        "members": members,
    }


@router.get("/alerts/summary")
async def get_alerts_summary(
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Summary of unresolved alerts grouped by severity.
    RESTRICTED: Admin and Manager only.
    """
    result = await db.execute(
        select(
            Alert.severity,
            func.count(Alert.id).label("count"),
        )
        .where(Alert.is_resolved == False)
        .group_by(Alert.severity)
    )

    summary = {row.severity.value: row.count for row in result.all()}

    return {
        "total_unresolved": sum(summary.values()),
        "by_severity": summary,
    }


@router.get("/scores/distribution")
async def get_score_distribution(
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Count of employees in each score band for today.
    Useful for a quick histogram on the dashboard.
    RESTRICTED: Admin and Manager only.

    Bands:
    - excellent:  81 - 100
    - good:       61 - 80
    - moderate:   41 - 60
    - low:        21 - 40
    - very_low:    0 - 20
    """
    today = date.today()

    result = await db.execute(
        select(DailyScoreSummary.daily_score).where(
            DailyScoreSummary.date == today
        )
    )
    scores = [row.daily_score for row in result.all()]

    distribution = {
        "excellent": sum(1 for s in scores if s > 80),
        "good": sum(1 for s in scores if 61 <= s <= 80),
        "moderate": sum(1 for s in scores if 41 <= s <= 60),
        "low": sum(1 for s in scores if 21 <= s <= 40),
        "very_low": sum(1 for s in scores if s <= 20),
    }

    return {
        "date": str(today),
        "total_employees_tracked": len(scores),
        "distribution": distribution,
    }