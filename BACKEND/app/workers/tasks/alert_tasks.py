from app.workers.celery_app import celery_app
from app.workers.tasks.score_tasks import run_async, make_session
from app.core.logging import get_logger

logger = get_logger(__name__)

LOW_PRODUCTIVITY_THRESHOLD = 30.0
EXCESSIVE_IDLE_HOURS = 3.0


@celery_app.task(
    name="app.workers.tasks.alert_tasks.check_alert_conditions",
    queue="alerts",
)
def check_alert_conditions() -> dict:
    """
    Check all employees for alert conditions.
    Runs every 30 minutes via Celery Beat.
    """

    async def _check():
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import select, and_
        from app.models.score import DailyScoreSummary
        from app.models.alert import Alert, AlertType, AlertSeverity
        from app.repositories.employee_repo import EmployeeRepository
        import uuid as uuid_lib

        today = datetime.now(timezone.utc).date()
        alerts_created = 0

        # make_session() called inside the coroutine
        SessionLocal = make_session()
        async with SessionLocal() as session:
            emp_repo = EmployeeRepository(session)
            employees = await emp_repo.get_all_active()

            for emp in employees:
                result = await session.execute(
                    select(DailyScoreSummary).where(
                        and_(
                            DailyScoreSummary.employee_id == emp.id,
                            DailyScoreSummary.date == today,
                        )
                    )
                )
                summary = result.scalar_one_or_none()

                # ── Low productivity alert ────────────────────────────
                if summary and summary.daily_score < LOW_PRODUCTIVITY_THRESHOLD:
                    existing = await session.execute(
                        select(Alert).where(
                            and_(
                                Alert.employee_id == emp.id,
                                Alert.alert_type == AlertType.LOW_PRODUCTIVITY,
                                Alert.is_resolved == False,
                            )
                        )
                    )
                    if not existing.scalar_one_or_none():
                        alert = Alert(
                            id=uuid_lib.uuid4(),
                            employee_id=emp.id,
                            alert_type=AlertType.LOW_PRODUCTIVITY,
                            severity=AlertSeverity.MEDIUM,
                            title="Low Productivity Alert",
                            message=(
                                f"Productivity score is {summary.daily_score:.1f}%, "
                                f"below the {LOW_PRODUCTIVITY_THRESHOLD}% threshold."
                            ),
                            triggered_at=datetime.now(timezone.utc),
                        )
                        session.add(alert)
                        alerts_created += 1

                # ── Excessive idle alert ──────────────────────────────
                if summary and summary.idle_seconds > (EXCESSIVE_IDLE_HOURS * 3600):
                    existing_idle = await session.execute(
                        select(Alert).where(
                            and_(
                                Alert.employee_id == emp.id,
                                Alert.alert_type == AlertType.EXCESSIVE_IDLE,
                                Alert.is_resolved == False,
                            )
                        )
                    )
                    if not existing_idle.scalar_one_or_none():
                        idle_hours = summary.idle_seconds / 3600
                        alert = Alert(
                            id=uuid_lib.uuid4(),
                            employee_id=emp.id,
                            alert_type=AlertType.EXCESSIVE_IDLE,
                            severity=AlertSeverity.LOW,
                            title="Excessive Idle Time Detected",
                            message=(
                                f"Employee was idle for {idle_hours:.1f} hours today, "
                                f"exceeding the {EXCESSIVE_IDLE_HOURS}h threshold."
                            ),
                            triggered_at=datetime.now(timezone.utc),
                        )
                        session.add(alert)
                        alerts_created += 1

            await session.commit()
            return {"alerts_created": alerts_created}

    result = run_async(_check())
    logger.info("Alert check completed", alerts_created=result["alerts_created"])
    return result