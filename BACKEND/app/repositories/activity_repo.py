from typing import List, Optional
from uuid import UUID
from datetime import datetime, date
from sqlalchemy import select, func, and_, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.base import BaseRepository
from app.models.activity import ActivityLog, BrowserActivity, IdleTime, ActivityCategory


class ActivityRepository(BaseRepository[ActivityLog]):
    """
    Time-series activity queries.
    These queries are optimized for TimescaleDB's chunked storage.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(ActivityLog, session)

    async def get_employee_activity_in_range(
        self,
        employee_id: UUID,
        start: datetime,
        end: datetime,
    ) -> List[ActivityLog]:
        """
        Get all activity for an employee between two timestamps.
        TimescaleDB will only scan relevant time chunks — much faster than
        a full table scan on billions of rows.
        """
        result = await self.session.execute(
            select(ActivityLog).where(
                and_(
                    ActivityLog.employee_id == employee_id,
                    ActivityLog.timestamp >= start,
                    ActivityLog.timestamp <= end,
                )
            ).order_by(ActivityLog.timestamp)
        )
        return list(result.scalars().all())

    async def get_category_totals_for_period(
        self,
        employee_id: UUID,
        start: datetime,
        end: datetime,
    ) -> dict:
        """
        Aggregate time per category for scoring.
        Returns: {productive: N, neutral: N, unproductive: N, idle: N}
        
        This uses TimescaleDB's time_bucket function for efficient aggregation.
        """
        result = await self.session.execute(
            select(
                ActivityLog.category,
                func.sum(ActivityLog.duration_seconds).label("total_seconds")
            ).where(
                and_(
                    ActivityLog.employee_id == employee_id,
                    ActivityLog.timestamp >= start,
                    ActivityLog.timestamp <= end,
                )
            ).group_by(ActivityLog.category)
        )
        rows = result.all()
        totals = {cat.value: 0 for cat in ActivityCategory}
        for row in rows:
            if row.category:
                totals[row.category.value] = int(row.total_seconds or 0)
        return totals

    async def get_daily_app_usage(
        self,
        employee_id: UUID,
        target_date: date,
    ) -> List[dict]:
        """Get application usage breakdown for a specific day."""
        start = datetime.combine(target_date, datetime.min.time())
        end = datetime.combine(target_date, datetime.max.time())

        result = await self.session.execute(
            select(
                ActivityLog.application_name,
                ActivityLog.category,
                func.sum(ActivityLog.duration_seconds).label("total_seconds"),
                func.count(ActivityLog.id).label("event_count"),
            ).where(
                and_(
                    ActivityLog.employee_id == employee_id,
                    ActivityLog.timestamp >= start,
                    ActivityLog.timestamp <= end,
                    ActivityLog.application_name.isnot(None),
                )
            ).group_by(ActivityLog.application_name, ActivityLog.category)
            .order_by(func.sum(ActivityLog.duration_seconds).desc())
        )
        return [dict(row._mapping) for row in result.all()]

    async def bulk_insert_activities(self, activities: List[dict]) -> int:
        """
        Efficiently insert many activity records at once.
        Much faster than individual inserts for bulk data.
        """
        if not activities:
            return 0
        await self.session.execute(
            ActivityLog.__table__.insert(),
            activities
        )
        await self.session.flush()
        return len(activities)


class BrowserActivityRepository(BaseRepository[BrowserActivity]):
    """Browser activity specific queries."""

    def __init__(self, session: AsyncSession):
        super().__init__(BrowserActivity, session)

    async def get_domain_usage_in_range(
        self,
        employee_id: UUID,
        start: datetime,
        end: datetime,
    ) -> List[dict]:
        result = await self.session.execute(
            select(
                BrowserActivity.domain,
                BrowserActivity.category,
                func.sum(BrowserActivity.duration_seconds).label("total_seconds"),
            ).where(
                and_(
                    BrowserActivity.employee_id == employee_id,
                    BrowserActivity.timestamp >= start,
                    BrowserActivity.timestamp <= end,
                    BrowserActivity.domain.isnot(None),
                )
            ).group_by(BrowserActivity.domain, BrowserActivity.category)
            .order_by(func.sum(BrowserActivity.duration_seconds).desc())
        )
        return [dict(row._mapping) for row in result.all()]

    async def bulk_insert(self, records: List[dict]) -> int:
        if not records:
            return 0
        await self.session.execute(
            BrowserActivity.__table__.insert(), records
        )
        await self.session.flush()
        return len(records)