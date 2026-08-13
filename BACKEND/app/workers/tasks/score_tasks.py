import asyncio
import uuid as uuid_lib
from uuid import UUID
from datetime import date, datetime, timezone, timedelta
from typing import Optional

from celery import shared_task
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from app.workers.celery_app import celery_app
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Event loop helper ─────────────────────────────────────────────────────────

def run_async(coro):
    """
    Run an async coroutine from a synchronous Celery task.

    Why we can't use the module-level engine:
    asyncpg connection pools are bound to the event loop that created them.
    The module-level engine (app.db.session.engine) is created when the
    FastAPI app starts, bound to FastAPI's event loop.
    Celery workers have their own event loop — reusing FastAPI's engine
    across loops causes: "Future attached to a different loop".

    Solution: each task creates its own engine + session factory inside
    its own event loop. The engine is disposed after the task completes
    so connections don't leak.
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        # Shut down the loop cleanly
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        loop.close()


def make_session() -> async_sessionmaker[AsyncSession]:
    """
    Create a FRESH async engine + session factory for this task's event loop.

    Called inside the async coroutine (after the new loop is set) so the
    engine is bound to the correct loop from the moment it is created.

    NullPool is used intentionally:
    - Celery tasks are short-lived; we don't want persistent connection pools
    - NullPool creates a new connection per request and closes it immediately
    - This avoids loop-binding issues entirely since no connections are reused
    """
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.DATABASE_URL,
        poolclass=NullPool,
        echo=False,
    )
    return async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )


# ── Tasks ─────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="app.workers.tasks.score_tasks.trigger_score_calculation",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    queue="scoring",
)
def trigger_score_calculation(self, employee_id: str) -> dict:
    """
    Triggered every time new activity is ingested.
    Calculates a fresh real-time score for the employee.
    """
    logger.info("Score calculation started", employee_id=employee_id)

    async def _calculate():
        # make_session() called INSIDE the coroutine so the engine
        # is created after asyncio.new_event_loop() sets the loop
        SessionLocal = make_session()
        async with SessionLocal() as session:
            from app.services.score_service import ScoreService
            service = ScoreService(session)
            score = await service.calculate_realtime_score(UUID(employee_id))
            await session.commit()
            return {
                "employee_id": employee_id,
                "score": score.score if score else None,
                "calculated_at": datetime.now(timezone.utc).isoformat(),
            }

    try:
        result = run_async(_calculate())
        logger.info(
            "Score calculated",
            employee_id=employee_id,
            score=result.get("score"),
        )
        return result
    except Exception as exc:
        logger.error(
            "Score calculation failed",
            employee_id=employee_id,
            error=str(exc),
        )
        raise self.retry(exc=exc)


@celery_app.task(
    name="app.workers.tasks.score_tasks.calculate_daily_score_for_employee",
    queue="scoring",
)
def calculate_daily_score_for_employee(
    employee_id: str,
    target_date: Optional[str] = None,
) -> dict:
    """Calculate and store daily score for one employee."""
    parsed_date = date.fromisoformat(target_date) if target_date else date.today()

    async def _calculate():
        SessionLocal = make_session()
        async with SessionLocal() as session:
            from app.services.score_service import ScoreService
            service = ScoreService(session)
            summary = await service.calculate_daily_score(UUID(employee_id), parsed_date)
            await session.commit()
            return {
                "employee_id": employee_id,
                "date": str(parsed_date),
                "score": summary.daily_score,
            }

    result = run_async(_calculate())
    logger.info("Daily score stored", **result)
    return result


@celery_app.task(
    name="app.workers.tasks.score_tasks.calculate_all_daily_scores",
    queue="scoring",
)
def calculate_all_daily_scores() -> dict:
    """
    Beat task: runs at midnight.
    Triggers daily score calculation for every active employee.
    Uses yesterday's date (today isn't over yet).
    """
    yesterday = date.today() - timedelta(days=1)

    async def _get_all_employees():
        SessionLocal = make_session()
        async with SessionLocal() as session:
            from app.repositories.employee_repo import EmployeeRepository
            repo = EmployeeRepository(session)
            employees = await repo.get_all_active()
            return [str(e.id) for e in employees]

    employee_ids = run_async(_get_all_employees())

    for emp_id in employee_ids:
        calculate_daily_score_for_employee.delay(emp_id, str(yesterday))

    logger.info(
        "Daily score tasks dispatched",
        count=len(employee_ids),
        date=str(yesterday),
    )
    return {"dispatched": len(employee_ids), "date": str(yesterday)}


@celery_app.task(
    name="app.workers.tasks.score_tasks.calculate_all_monthly_scores",
    queue="scoring",
)
def calculate_all_monthly_scores() -> dict:
    """
    Beat task: runs on 1st of each month at 1 AM.
    Calculates monthly summaries from daily scores.
    """
    last_month = date.today().replace(day=1) - timedelta(days=1)
    year = last_month.year
    month = last_month.month

    async def _calculate_monthly():
        from sqlalchemy import select, and_, extract
        from app.models.score import DailyScoreSummary, MonthlyScoreSummary
        from app.repositories.employee_repo import EmployeeRepository

        SessionLocal = make_session()
        async with SessionLocal() as session:
            repo = EmployeeRepository(session)
            employees = await repo.get_all_active()
            count = 0

            for emp in employees:
                result = await session.execute(
                    select(DailyScoreSummary).where(
                        and_(
                            DailyScoreSummary.employee_id == emp.id,
                            extract("year", DailyScoreSummary.date) == year,
                            extract("month", DailyScoreSummary.date) == month,
                        )
                    )
                )
                daily_scores = result.scalars().all()

                if not daily_scores:
                    continue

                scores = [d.daily_score for d in daily_scores]
                avg_score = sum(scores) / len(scores)
                total_prod_hours = sum(
                    d.productive_seconds for d in daily_scores
                ) / 3600.0

                monthly = MonthlyScoreSummary(
                    id=uuid_lib.uuid4(),
                    employee_id=emp.id,
                    year=year,
                    month=month,
                    average_daily_score=round(avg_score, 2),
                    highest_daily_score=max(scores),
                    lowest_daily_score=min(scores),
                    total_productive_hours=round(total_prod_hours, 2),
                    total_working_days=len(daily_scores),
                    days_above_threshold=sum(1 for s in scores if s >= 60),
                )
                session.add(monthly)
                count += 1

            await session.commit()
            return {"processed": count, "year": year, "month": month}

    result = run_async(_calculate_monthly())
    logger.info("Monthly scores calculated", **result)
    return result