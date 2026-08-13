from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.activity_repo import ActivityRepository, BrowserActivityRepository
from app.repositories.employee_repo import EmployeeRepository
from app.schemas.activity import BulkActivityIngest, IdleTimeIngest
from app.models.activity import ActivityCategory
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError
from app.workers.tasks.score_tasks import trigger_score_calculation

logger = get_logger(__name__)

# ── Application Classification Rules ─────────────────────────────────
# Map application names/keywords to productivity categories
# In production this would be in the database (configurable by admin)
PRODUCTIVE_APPS = {
    "vscode", "code", "intellij", "pycharm", "webstorm", "vim", "nvim",
    "terminal", "iterm", "postman", "figma", "jira", "confluence",
    "notion", "excel", "word", "powerpoint", "slack", "teams",
    "zoom", "meet", "github", "gitlab", "linear",
}

UNPRODUCTIVE_APPS = {
    "youtube", "netflix", "twitch", "steam", "discord", "reddit",
    "facebook", "instagram", "tiktok", "twitter", "spotify",
    "vlc", "games",
}

PRODUCTIVE_DOMAINS = {
    "github.com", "gitlab.com", "stackoverflow.com", "docs.google.com",
    "confluence", "jira", "notion.so", "figma.com", "linear.app",
    "aws.amazon.com", "console.cloud.google.com",
}

UNPRODUCTIVE_DOMAINS = {
    "youtube.com", "netflix.com", "facebook.com", "instagram.com",
    "twitter.com", "reddit.com", "tiktok.com", "twitch.tv",
}


def classify_application(app_name: Optional[str]) -> ActivityCategory:
    """
    Classify an application as productive/neutral/unproductive.
    
    In production, this logic would pull from a DB table that admins can configure.
    For now, we use keyword matching.
    """
    if not app_name:
        return ActivityCategory.UNKNOWN

    app_lower = app_name.lower()

    for keyword in PRODUCTIVE_APPS:
        if keyword in app_lower:
            return ActivityCategory.PRODUCTIVE

    for keyword in UNPRODUCTIVE_APPS:
        if keyword in app_lower:
            return ActivityCategory.UNPRODUCTIVE

    return ActivityCategory.NEUTRAL


def classify_domain(domain: Optional[str]) -> ActivityCategory:
    """Classify a browser domain."""
    if not domain:
        return ActivityCategory.UNKNOWN

    domain_lower = domain.lower()

    for prod_domain in PRODUCTIVE_DOMAINS:
        if prod_domain in domain_lower:
            return ActivityCategory.PRODUCTIVE

    for unprod_domain in UNPRODUCTIVE_DOMAINS:
        if unprod_domain in domain_lower:
            return ActivityCategory.UNPRODUCTIVE

    return ActivityCategory.NEUTRAL


class ActivityService:
    """
    Handles all activity ingestion logic.
    
    Flow:
    1. Agent sends bulk activity
    2. We look up employee by device_id
    3. Classify each activity
    4. Bulk insert into DB
    5. Dispatch async Celery task to recalculate score
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.activity_repo = ActivityRepository(session)
        self.browser_repo = BrowserActivityRepository(session)
        self.employee_repo = EmployeeRepository(session)

    async def ingest_bulk_activity(self, payload: BulkActivityIngest) -> dict:
        """
        Main entry point for bulk activity ingestion.
        Returns counts of inserted records.
        """
        # Look up employee by device ID
        employee = await self.employee_repo.get_by_device_id(payload.device_id)
        if not employee:
            raise NotFoundError("Employee", f"device_id={payload.device_id}")

        employee_id = employee.id
        now = datetime.now(timezone.utc)

        # Prepare activity records with classification
        import asyncio
        from app.services.gemini_service import gemini_classifier

        classify_tasks = [
            gemini_classifier.classify(
                app_name=act.application_name,
                window_title=act.window_title
            )
            for act in payload.activities
        ]
        activity_categories = await asyncio.gather(*classify_tasks) if classify_tasks else []

        activity_records = []
        for act, category in zip(payload.activities, activity_categories):
            activity_records.append({
                "employee_id": employee_id,
                "timestamp": act.timestamp,
                "application_name": act.application_name,
                "window_title": act.window_title,
                "duration_seconds": act.duration_seconds,
                "category": category,
                "is_active": act.is_active,
                "metadata": act.metadata,
                "created_at": now,
                "updated_at": now,
            })

        # Prepare browser records with classification
        browser_classify_tasks = [
            gemini_classifier.classify(
                app_name=b.browser_name,
                window_title=b.page_title,
                url_or_domain=b.domain
            )
            for b in payload.browser_activities
        ]
        browser_categories = await asyncio.gather(*browser_classify_tasks) if browser_classify_tasks else []

        browser_records = []
        for b, category in zip(payload.browser_activities, browser_categories):
            browser_records.append({
                "employee_id": employee_id,
                "timestamp": b.timestamp,
                "url": b.url,
                "domain": b.domain,
                "page_title": b.page_title,
                "duration_seconds": b.duration_seconds,
                "browser_name": b.browser_name,
                "category": category,
                "is_active_tab": b.is_active_tab,
                "created_at": now,
                "updated_at": now,
            })

        # Bulk insert
        activity_count = await self.activity_repo.bulk_insert_activities(activity_records)
        browser_count = await self.browser_repo.bulk_insert(browser_records)

        logger.info(
            "Activity ingested",
            employee_id=str(employee_id),
            activity_count=activity_count,
            browser_count=browser_count,
        )

        # Dispatch background score calculation
        # This is async — we don't wait for it to complete
        trigger_score_calculation.delay(str(employee_id))

        return {
            "activity_count": activity_count,
            "browser_count": browser_count,
            "employee_id": str(employee_id),
        }

    async def ingest_idle_time(self, payload: IdleTimeIngest) -> dict:
        """Record an idle period for an employee."""
        employee = await self.employee_repo.get_by_device_id(payload.device_id)
        if not employee:
            raise NotFoundError("Employee", f"device_id={payload.device_id}")

        from app.models.activity import IdleTime
        idle = IdleTime(
            employee_id=employee.id,
            start_time=payload.start_time,
            end_time=payload.end_time,
            duration_seconds=payload.duration_seconds,
            reason=payload.reason,
        )
        self.session.add(idle)
        await self.session.flush()

        return {"idle_id": str(idle.id), "employee_id": str(employee.id)}