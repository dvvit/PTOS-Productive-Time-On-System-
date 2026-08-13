from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "ptos_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.tasks.score_tasks",
        "app.workers.tasks.alert_tasks",
        "app.workers.tasks.report_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    result_expires=3600,

    task_routes={
        "app.workers.tasks.score_tasks.*": {"queue": "scoring"},
        "app.workers.tasks.alert_tasks.*": {"queue": "alerts"},
        "app.workers.tasks.report_tasks.*": {"queue": "default"},
    },

    beat_schedule={
        "daily-score-calculation": {
            "task": "app.workers.tasks.score_tasks.calculate_all_daily_scores",
            "schedule": crontab(hour=0, minute=0),
            "options": {"queue": "scoring"},
        },
        "monthly-score-calculation": {
            "task": "app.workers.tasks.score_tasks.calculate_all_monthly_scores",
            "schedule": crontab(hour=1, minute=0, day_of_month=1),
            "options": {"queue": "scoring"},
        },
        "alert-check": {
            "task": "app.workers.tasks.alert_tasks.check_alert_conditions",
            "schedule": 1800,
            "options": {"queue": "alerts"},
        },
        "weekly-report-generation": {
            "task": "app.workers.tasks.report_tasks.generate_weekly_report",
            "schedule": crontab(hour=8, minute=0, day_of_week=1),
            "options": {"queue": "default"},
        },
    },
)


# CRITICAL: Import ALL models here so SQLAlchemy's mapper can resolve
# all relationship string references ("User", "Employee", "Team", etc.)
# when the Celery worker process starts.
#
# Without this, models are imported in arbitrary order depending on which
# task module loads first. If Employee loads before User, the string "User"
# in Employee.user relationship cannot be resolved → InvalidRequestError.
#
# Importing all models here guarantees they are all registered in
# SQLAlchemy's mapper registry before any task executes.
def register_models():
    from app.models.user import User          # noqa: F401
    from app.models.employee import Employee  # noqa: F401
    from app.models.team import Team          # noqa: F401
    from app.models.activity import (         # noqa: F401
        ActivityLog, BrowserActivity, AppUsage, IdleTime
    )
    from app.models.score import (            # noqa: F401
        ProductivityScore, DailyScoreSummary, MonthlyScoreSummary
    )
    from app.models.alert import Alert        # noqa: F401
    from app.models.audit import AuditLog     # noqa: F401


register_models()