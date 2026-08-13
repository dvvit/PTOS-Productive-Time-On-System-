from typing import List, Optional
from uuid import UUID
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.repositories.base import BaseRepository
from app.models.team import Team
from app.models.employee import Employee, EmploymentStatus  


class TeamRepository(BaseRepository[Team]):
    """
    All database queries related to teams.

    Uses selectinload() for eager loading relationships to avoid
    the N+1 query problem — loading manager and members in one
    query instead of one query per row.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(Team, session)

    async def get_by_id_with_relations(self, team_id: UUID) -> Optional[Team]:
        """
        Fetch a team with its manager and members eagerly loaded.
        Used for detail views where we need full relationship data.
        """
        result = await self.session.execute(
            select(Team)
            .options(
                selectinload(Team.manager),
                selectinload(Team.members),
            )
            .where(Team.id == team_id)
        )
        return result.scalar_one_or_none()

    async def get_by_name(self, team_name: str) -> Optional[Team]:
        """Check if a team with this name already exists."""
        result = await self.session.execute(
            select(Team).where(Team.team_name == team_name)
        )
        return result.scalar_one_or_none()

    async def get_all_with_member_counts(
        self,
        skip: int = 0,
        limit: int = 100,
        active_only: bool = True,
    ) -> List[dict]:
        """
        Fetch all teams with their member count in a single query.

        Uses LEFT JOIN + GROUP BY instead of loading each team's
        members individually. Much more efficient at scale.

        Compares against EmploymentStatus.ACTIVE enum member,
        not the raw string "active".
        """
        query = (
            select(
                Team,
                func.count(Employee.id).label("member_count"),
            )
            .outerjoin(
                Employee,
                and_(
                    Employee.team_id == Team.id,
                    Employee.status == EmploymentStatus.ACTIVE,  
                )
            )
            .options(selectinload(Team.manager))
            .group_by(Team.id)
        )

        if active_only:
            query = query.where(Team.is_active == True)

        query = query.order_by(Team.team_name).offset(skip).limit(limit)
        result = await self.session.execute(query)

        rows = result.all()
        return [
            {"team": row.Team, "member_count": row.member_count}
            for row in rows
        ]

    async def count_active(self) -> int:
        """Count all active teams."""
        result = await self.session.execute(
            select(func.count(Team.id)).where(Team.is_active == True)
        )
        return result.scalar_one()

    async def get_members(self, team_id: UUID) -> List[Employee]:
        """
        Fetch all active employees belonging to a team.

        FIX: Compare against EmploymentStatus.ACTIVE (the enum member)
        instead of the raw string "active".

        Why this matters:
        SQLAlchemy maps the 'status' column to the EmploymentStatus enum.
        When you compare against a plain string, SQLAlchemy may not match
        it correctly against the stored enum value, causing the WHERE clause
        to silently return zero rows even though the data exists.
        Always compare enum columns against their enum members.
        """
        result = await self.session.execute(
            select(Employee).where(
                and_(
                    Employee.team_id == team_id,
                    Employee.status == EmploymentStatus.ACTIVE,  
                )
            ).order_by(Employee.full_name)
        )
        return list(result.scalars().all())

    async def get_by_manager_id(self, manager_id: UUID) -> Optional[Team]:
        """Find the team managed by a specific employee."""
        result = await self.session.execute(
            select(Team).where(
                and_(
                    Team.manager_id == manager_id,
                    Team.is_active == True,
                )
            )
        )
        return result.scalar_one_or_none()

    async def assign_member(
        self, team_id: UUID, employee_id: UUID
    ) -> Optional[Employee]:
        """
        Assign an employee to a team by updating their team_id.
        Returns the updated employee or None if not found.
        """
        result = await self.session.execute(
            select(Employee).where(Employee.id == employee_id)
        )
        employee = result.scalar_one_or_none()
        if not employee:
            return None
        employee.team_id = team_id
        await self.session.flush()
        await self.session.refresh(employee)
        return employee

    async def remove_member(
        self, team_id: UUID, employee_id: UUID
    ) -> Optional[Employee]:
        """
        Remove an employee from a team by nulling their team_id.
        Only removes if the employee actually belongs to this team.
        """
        result = await self.session.execute(
            select(Employee).where(
                and_(
                    Employee.id == employee_id,
                    Employee.team_id == team_id,
                )
            )
        )
        employee = result.scalar_one_or_none()
        if not employee:
            return None
        employee.team_id = None
        await self.session.flush()
        await self.session.refresh(employee)
        return employee

    async def name_exists(
        self, team_name: str, exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if team name is taken (excluding current team on update)."""
        query = select(Team).where(Team.team_name == team_name)
        if exclude_id:
            query = query.where(Team.id != exclude_id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none() is not None