from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.base import BaseRepository
from app.models.employee import Employee, EmploymentStatus


class EmployeeRepository(BaseRepository[Employee]):

    def __init__(self, session: AsyncSession):
        super().__init__(Employee, session)

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> List[Employee]:
        """Fetch paginated employees with optional filters and search."""
        query = select(self.model)

        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field) and value is not None:
                    query = query.where(getattr(self.model, field) == value)

        if search:
            query = query.where(
                or_(
                    self.model.full_name.ilike(f"%{search}%"),
                    self.model.employee_code.ilike(f"%{search}%"),
                )
            )

        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def count(
        self,
        filters: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> int:
        """Count employees matching filters and search."""
        query = select(func.count()).select_from(self.model)

        if filters:
            for field, value in filters.items():
                if hasattr(self.model, field) and value is not None:
                    query = query.where(getattr(self.model, field) == value)

        if search:
            query = query.where(
                or_(
                    self.model.full_name.ilike(f"%{search}%"),
                    self.model.employee_code.ilike(f"%{search}%"),
                )
            )

        result = await self.session.execute(query)
        return result.scalar_one()

    async def get_by_device_id(self, device_id: str) -> Optional[Employee]:
        result = await self.session.execute(
            select(Employee).where(
                and_(Employee.device_id == device_id, Employee.status == EmploymentStatus.ACTIVE)
            )
        )
        return result.scalar_one_or_none()

    async def get_by_employee_code(self, code: str) -> Optional[Employee]:
        result = await self.session.execute(
            select(Employee).where(Employee.employee_code == code)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Optional[Employee]:
        result = await self.session.execute(
            select(Employee).where(Employee.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def get_all_active(self) -> List[Employee]:
        result = await self.session.execute(
            select(Employee).where(Employee.status == EmploymentStatus.ACTIVE)
        )
        return list(result.scalars().all())

    async def get_by_team(self, team_id: UUID) -> List[Employee]:
        result = await self.session.execute(
            select(Employee).where(
                and_(
                    Employee.team_id == team_id,
                    Employee.status == EmploymentStatus.ACTIVE,
                )
            )
        )
        return list(result.scalars().all())