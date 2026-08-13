from typing import Optional
from uuid import UUID
from datetime import date
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies.db import get_db
from app.dependencies.auth import require_admin_or_manager
from app.schemas.score import ScoreResponse, DailyScoreResponse, MonthlyScoreResponse
from app.repositories.score_repo import ScoreRepository, DailyScoreRepository
from app.models.user import User
from app.models.score import ScoreType
from app.core.exceptions import raise_not_found
from datetime import date as date_type
from app.workers.tasks.score_tasks import (
    calculate_daily_score_for_employee,
    trigger_score_calculation,
)

router = APIRouter(prefix="/scores", tags=["Scores"])

# ─── CRITICAL: ALL score endpoints require admin or manager role ──────
# Employees CANNOT access any of these endpoints


@router.get("/employees/{employee_id}/realtime", response_model=ScoreResponse)
async def get_realtime_score(
    employee_id: UUID,
    current_user: User = Depends(require_admin_or_manager),  # ENFORCED
    db: AsyncSession = Depends(get_db),
):
    """
    Get the latest real-time productivity score for an employee.
    RESTRICTED: Admin and Manager only.
    """
    repo = ScoreRepository(db)
    score = await repo.get_latest_score(employee_id, ScoreType.REALTIME)
    if not score:
        raise_not_found("Score", str(employee_id))
    return score


@router.get("/employees/{employee_id}/daily", response_model=list[DailyScoreResponse])
async def get_daily_scores(
    employee_id: UUID,
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(require_admin_or_manager),  # ENFORCED
    db: AsyncSession = Depends(get_db),
):
    """
    Get daily score history for an employee.
    RESTRICTED: Admin and Manager only.
    """
    repo = DailyScoreRepository(db)
    return await repo.get_employee_history(employee_id, days)


@router.get("/employees/{employee_id}/monthly", response_model=list[MonthlyScoreResponse])
async def get_monthly_scores(
    employee_id: UUID,
    year: Optional[int] = Query(None),
    current_user: User = Depends(require_admin_or_manager),  # ENFORCED
    db: AsyncSession = Depends(get_db),
):
    """
    Get monthly score summaries for an employee.
    RESTRICTED: Admin and Manager only.
    """
    from sqlalchemy import select, and_, extract
    from app.models.score import MonthlyScoreSummary

    query = select(MonthlyScoreSummary).where(
        MonthlyScoreSummary.employee_id == employee_id
    )
    if year:
        query = query.where(extract("year", MonthlyScoreSummary.year) == year)

    result = await db.execute(query.order_by(
        MonthlyScoreSummary.year.desc(),
        MonthlyScoreSummary.month.desc()
    ))
    return list(result.scalars().all())


@router.get("/employees/{employee_id}/date/{target_date}", response_model=DailyScoreResponse)
async def get_score_for_date(
    employee_id: UUID,
    target_date: date,
    current_user: User = Depends(require_admin_or_manager),  # ENFORCED
    db: AsyncSession = Depends(get_db),
):
    """Get score for a specific date. RESTRICTED: Admin and Manager only."""
    repo = DailyScoreRepository(db)
    summary = await repo.get_by_employee_and_date(employee_id, target_date)
    if not summary:
        raise_not_found("Daily score", f"{employee_id} on {target_date}")
    return summary

@router.post(
    "/employees/{employee_id}/calculate-realtime",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Manually trigger realtime score calculation",
    description=(
        "Dispatch a Celery task to recalculate the realtime score now. "
        "Use after sending historical activity with --realtime flag. "
        "**Admin and Manager only.**"
    ),
)
async def trigger_realtime_score(
    employee_id: UUID,
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Manually trigger realtime score calculation for an employee.
    The task runs async — poll GET /realtime after a few seconds.
    """
    from app.repositories.employee_repo import EmployeeRepository
    repo = EmployeeRepository(db)
    employee = await repo.get_by_id(employee_id)
    if not employee:
        raise_not_found("Employee", str(employee_id))

    trigger_score_calculation.delay(str(employee_id))

    return {
        "status": "accepted",
        "message": "Realtime score calculation dispatched to Celery",
        "employee_id": str(employee_id),
        "poll_url": f"/api/v1/scores/employees/{employee_id}/realtime",
    }


@router.post(
    "/employees/{employee_id}/calculate-daily",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Manually trigger daily score calculation",
    description=(
        "Dispatch a Celery task to calculate the daily score for a specific date. "
        "Use this to generate scores from historical log files. "
        "Defaults to today if no date provided. "
        "**Admin and Manager only.**"
    ),
)
async def trigger_daily_score(
    employee_id: UUID,
    target_date: Optional[date_type] = Query(
        None,
        description="Date to calculate score for (YYYY-MM-DD). Defaults to today.",
        example="2026-06-01",
    ),
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Manually trigger daily score calculation.

    For historical log replay:
    1. Send log via fake agent (without --realtime flag, keep original timestamps)
    2. Call this endpoint with target_date=2026-06-01
    3. Poll GET /employees/{id}/daily to see the score appear
    """
    from app.repositories.employee_repo import EmployeeRepository
    repo = EmployeeRepository(db)
    employee = await repo.get_by_id(employee_id)
    if not employee:
        raise_not_found("Employee", str(employee_id))

    date_str = str(target_date) if target_date else str(date_type.today())
    calculate_daily_score_for_employee.delay(str(employee_id), date_str)

    return {
        "status": "accepted",
        "message": f"Daily score calculation dispatched for {date_str}",
        "employee_id": str(employee_id),
        "target_date": date_str,
        "poll_url": f"/api/v1/scores/employees/{employee_id}/daily",
    }