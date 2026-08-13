from app.workers.celery_app import celery_app
from app.workers.tasks.score_tasks import run_async, make_session
from app.core.logging import get_logger

logger = get_logger(__name__)


@celery_app.task(
    name="app.workers.tasks.report_tasks.generate_weekly_report",
    queue="default",
)
def generate_weekly_report() -> dict:
    """Generate a weekly productivity report for all employees."""
    from datetime import date, timedelta

    async def _generate():
        from sqlalchemy import select, and_, func
        from app.models.score import DailyScoreSummary

        today = date.today()
        week_start = today - timedelta(days=7)

        SessionLocal = make_session()
        async with SessionLocal() as session:
            result = await session.execute(
                select(
                    DailyScoreSummary.employee_id,
                    func.avg(DailyScoreSummary.daily_score).label("avg_score"),
                    func.max(DailyScoreSummary.daily_score).label("max_score"),
                    func.min(DailyScoreSummary.daily_score).label("min_score"),
                    func.sum(DailyScoreSummary.productive_seconds).label("total_productive"),
                    func.count(DailyScoreSummary.id).label("days_tracked"),
                ).where(
                    and_(
                        DailyScoreSummary.date >= week_start,
                        DailyScoreSummary.date <= today,
                    )
                ).group_by(DailyScoreSummary.employee_id)
            )
            rows = result.all()
            report = [
                {
                    "employee_id": str(row.employee_id),
                    "week_start": str(week_start),
                    "week_end": str(today),
                    "avg_score": round(float(row.avg_score or 0), 2),
                    "max_score": round(float(row.max_score or 0), 2),
                    "min_score": round(float(row.min_score or 0), 2),
                    "total_productive_hours": round(float(row.total_productive or 0) / 3600, 2),
                    "days_tracked": row.days_tracked,
                }
                for row in rows
            ]
            logger.info("Weekly report generated", employee_count=len(report))
            return {"report": report, "generated_for_week": str(week_start)}

    return run_async(_generate())


@celery_app.task(
    name="app.workers.tasks.report_tasks.generate_monthly_report",
    queue="default",
)
def generate_monthly_report(year: int = None, month: int = None) -> dict:
    """Generate a monthly productivity report."""
    from datetime import date

    async def _generate():
        from sqlalchemy import select, and_
        from app.models.score import MonthlyScoreSummary

        today = date.today()
        target_year = year or (today.year if today.month > 1 else today.year - 1)
        target_month = month or (today.month - 1 if today.month > 1 else 12)

        SessionLocal = make_session()
        async with SessionLocal() as session:
            result = await session.execute(
                select(MonthlyScoreSummary).where(
                    and_(
                        MonthlyScoreSummary.year == target_year,
                        MonthlyScoreSummary.month == target_month,
                    )
                ).order_by(MonthlyScoreSummary.average_daily_score.desc())
            )
            summaries = result.scalars().all()
            report = [
                {
                    "employee_id": str(s.employee_id),
                    "year": s.year,
                    "month": s.month,
                    "average_daily_score": s.average_daily_score,
                    "highest_daily_score": s.highest_daily_score,
                    "lowest_daily_score": s.lowest_daily_score,
                    "total_productive_hours": s.total_productive_hours,
                    "total_working_days": s.total_working_days,
                    "days_above_threshold": s.days_above_threshold,
                }
                for s in summaries
            ]
            logger.info(
                "Monthly report generated",
                year=target_year,
                month=target_month,
                employee_count=len(report),
            )
            return {"report": report, "year": target_year, "month": target_month}

    return run_async(_generate())