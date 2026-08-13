from typing import Optional
from uuid import UUID
from math import ceil
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.employee_repo import EmployeeRepository
from app.schemas.employee import EmployeeCreate, EmployeeUpdate, EmployeeListResponse, EmployeeResponse
from app.models.employee import EmploymentStatus
from app.core.exceptions import NotFoundError, DuplicateError
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmployeeService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = EmployeeRepository(session)

    async def _populate_realtime_fields(self, items: list) -> list[EmployeeResponse]:
        from sqlalchemy import and_, desc, select
        from app.models.activity import ActivityLog
        from app.models.score import DailyScoreSummary
        from datetime import date, datetime, timezone, timedelta

        employee_ids = [e.id for e in items]
        latest_activities = {}
        daily_scores = {}

        if employee_ids:
            # 1. Fetch latest activity logs using DISTINCT ON
            act_query = (
                select(ActivityLog)
                .distinct(ActivityLog.employee_id)
                .where(ActivityLog.employee_id.in_(employee_ids))
                .order_by(ActivityLog.employee_id, desc(ActivityLog.timestamp))
            )
            act_result = await self.session.execute(act_query)
            for act in act_result.scalars().all():
                latest_activities[act.employee_id] = act

            # 2. Fetch daily score summaries for today
            today = date.today()
            score_query = (
                select(DailyScoreSummary)
                .where(
                    and_(
                        DailyScoreSummary.employee_id.in_(employee_ids),
                        DailyScoreSummary.date == today
                    )
                )
            )
            score_result = await self.session.execute(score_query)
            for score in score_result.scalars().all():
                daily_scores[score.employee_id] = score.daily_score

        responses = []
        now_utc = datetime.now(timezone.utc)
        for emp in items:
            resp = EmployeeResponse.model_validate(emp)
            
            # Default values
            resp.ptos_score = daily_scores.get(emp.id, 0.0)
            resp.realtime_status = "Offline"
            resp.current_app = "None"
            resp.last_active_time = None
            
            act = latest_activities.get(emp.id)
            if act:
                resp.last_active_time = act.timestamp
                resp.current_app = act.application_name or "Unknown"
                
                # Check if active within the last 5 minutes
                is_recent = (now_utc - act.timestamp) < timedelta(minutes=5)
                if is_recent:
                    resp.realtime_status = "Active"
                else:
                    resp.realtime_status = "Offline"
            
            responses.append(resp)
            
        return responses

    async def list_employees(
        self,
        page: int,
        page_size: int,
        department: Optional[str],
        status: Optional[str],
        team_id: Optional[UUID],
        search: Optional[str] = None,
    ) -> EmployeeListResponse:
        filters = {}
        if department:
            filters["department"] = department
        if status:
            filters["status"] = status
        if team_id:
            filters["team_id"] = team_id

        skip = (page - 1) * page_size
        items = await self.repo.get_all(skip=skip, limit=page_size, filters=filters, search=search)
        total = await self.repo.count(filters=filters, search=search)

        populated_items = await self._populate_realtime_fields(items)

        return EmployeeListResponse(
            items=populated_items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=ceil(total / page_size) if total > 0 else 1,
        )

    async def create_employee(self, data: EmployeeCreate) -> EmployeeResponse:
        # Check for duplicate code
        if await self.repo.get_by_employee_code(data.employee_code):
            raise DuplicateError("Employee", "employee_code", data.employee_code)

        # Check for duplicate email
        if await self.repo.get_by_email(data.email):
            raise DuplicateError("Employee", "email", data.email)

        employee = await self.repo.create(data.model_dump())
        logger.info("Employee created", employee_code=data.employee_code)
        
        populated = await self._populate_realtime_fields([employee])
        return populated[0]

    async def get_employee(self, employee_id: UUID) -> EmployeeResponse:
        employee = await self.repo.get_by_id(employee_id)
        if not employee:
            raise NotFoundError("Employee", str(employee_id))
        populated = await self._populate_realtime_fields([employee])
        return populated[0]

    async def update_employee(self, employee_id: UUID, data: EmployeeUpdate) -> EmployeeResponse:
        employee = await self.repo.get_by_id(employee_id)
        if not employee:
            raise NotFoundError("Employee", str(employee_id))

        updated = await self.repo.update(employee_id, data.model_dump(exclude_none=True))
        return EmployeeResponse.model_validate(updated)

    async def deactivate_employee(self, employee_id: UUID) -> None:
        employee = await self.repo.get_by_id(employee_id)
        if not employee:
            raise NotFoundError("Employee", str(employee_id))

        await self.repo.update(employee_id, {"status": EmploymentStatus.INACTIVE})
        logger.info("Employee deactivated", employee_id=str(employee_id))