from math import ceil
from typing import Optional
from uuid import UUID
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from app.repositories.team_repo import TeamRepository
from app.repositories.employee_repo import EmployeeRepository
from app.schemas.team import (
    TeamCreate, TeamUpdate,
    TeamResponse, TeamDetailResponse, TeamListResponse,
    TeamMemberInfo, TeamManagerInfo, TeamDashboardResponse,
)
from app.models.team import Team
from app.models.score import DailyScoreSummary
from app.core.exceptions import NotFoundError, DuplicateError, AuthorizationError
from app.core.logging import get_logger
import uuid as uuid_module

logger = get_logger(__name__)


def _build_team_response(team: Team, member_count: int = 0) -> TeamResponse:
    """
    Convert a Team ORM object into a TeamResponse schema.

    We build this manually rather than using model_validate() because
    member_count is a computed field (from a JOIN), not a column on Team.
    """
    manager_info = None
    if team.manager:
        manager_info = TeamManagerInfo(
            id=team.manager.id,
            full_name=team.manager.full_name,
            email=team.manager.email,
            job_title=team.manager.job_title,
        )

    return TeamResponse(
        id=team.id,
        team_name=team.team_name,
        description=team.description,
        department=team.department,
        is_active=team.is_active,
        manager_id=team.manager_id,
        manager=manager_info,
        member_count=member_count,
        created_at=team.created_at,
        updated_at=team.updated_at,
    )


def _build_team_detail_response(
    team: Team, members: list, member_count: int = 0
) -> TeamDetailResponse:
    """Build extended team response including member list."""
    base = _build_team_response(team, member_count)
    member_infos = [
        TeamMemberInfo(
            id=m.id,
            employee_code=m.employee_code,
            full_name=m.full_name,
            email=m.email,
            job_title=m.job_title,
            department=m.department.value,
            status=m.status.value,
        )
        for m in members
    ]
    return TeamDetailResponse(**base.model_dump(), members=member_infos)


class TeamService:
    """
    Business logic for all team operations.

    RBAC rules enforced here:
    - Admin: all operations
    - Manager: read their own team + team dashboard only
    - Employee: read their own team only
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.team_repo = TeamRepository(session)
        self.employee_repo = EmployeeRepository(session)

    # ── READ ──────────────────────────────────────────────────────────

    async def list_teams(
        self,
        page: int,
        page_size: int,
        active_only: bool = True,
    ) -> TeamListResponse:
        """List all teams with member counts. Admin and Manager access."""
        skip = (page - 1) * page_size
        rows = await self.team_repo.get_all_with_member_counts(
            skip=skip, limit=page_size, active_only=active_only
        )
        total = await self.team_repo.count_active()

        items = [
            _build_team_response(row["team"], row["member_count"])
            for row in rows
        ]

        return TeamListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=ceil(total / page_size) if total > 0 else 1,
        )

    async def get_team(self, team_id: UUID) -> TeamDetailResponse:
        """Get full team details with members."""
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        members = await self.team_repo.get_members(team_id)
        return _build_team_detail_response(team, members, len(members))

    async def get_team_members(self, team_id: UUID) -> list:
        """Get all active members of a team."""
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        members = await self.team_repo.get_members(team_id)
        return [
            TeamMemberInfo(
                id=m.id,
                employee_code=m.employee_code,
                full_name=m.full_name,
                email=m.email,
                job_title=m.job_title,
                department=m.department.value,
                status=m.status.value,
            )
            for m in members
        ]

    # ── WRITE ─────────────────────────────────────────────────────────

    async def create_team(self, data: TeamCreate) -> TeamDetailResponse:
        """Create a new team. Admin only."""
        # Check for duplicate name
        if await self.team_repo.name_exists(data.team_name):
            raise DuplicateError("Team", "team_name", data.team_name)

        # Validate manager exists if provided
        if data.manager_id:
            manager = await self.employee_repo.get_by_id(data.manager_id)
            if not manager:
                raise NotFoundError("Employee (manager)", str(data.manager_id))

        team = Team(
            id=uuid_module.uuid4(),
            team_name=data.team_name,
            description=data.description,
            department=data.department,
            manager_id=data.manager_id,
            is_active=True,
        )
        self.session.add(team)
        await self.session.flush()
        await self.session.refresh(team)

        # Reload with relationships
        team = await self.team_repo.get_by_id_with_relations(team.id)
        logger.info("Team created", team_id=str(team.id), team_name=team.team_name)
        return _build_team_detail_response(team, [], 0)

    async def update_team(
        self, team_id: UUID, data: TeamUpdate
    ) -> TeamDetailResponse:
        """Update team details. Admin only."""
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        # Check name uniqueness if changing name
        if data.team_name and data.team_name != team.team_name:
            if await self.team_repo.name_exists(data.team_name, exclude_id=team_id):
                raise DuplicateError("Team", "team_name", data.team_name)

        # Validate new manager if changing manager
        if data.manager_id and data.manager_id != team.manager_id:
            manager = await self.employee_repo.get_by_id(data.manager_id)
            if not manager:
                raise NotFoundError("Employee (manager)", str(data.manager_id))

        # Apply updates — only fields that were actually provided
        update_data = data.model_dump(exclude_none=True)
        for field, value in update_data.items():
            setattr(team, field, value)

        await self.session.flush()

        # Reload fresh with relationships
        team = await self.team_repo.get_by_id_with_relations(team_id)
        members = await self.team_repo.get_members(team_id)

        logger.info("Team updated", team_id=str(team_id))
        return _build_team_detail_response(team, members, len(members))

    async def deactivate_team(self, team_id: UUID) -> None:
        """
        Soft-delete a team by marking it inactive.
        Does NOT remove employees from the team — they retain their
        team_id so historical data is preserved. Admins can reassign
        them to a new team separately.
        """
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        team.is_active = False
        await self.session.flush()
        logger.info("Team deactivated", team_id=str(team_id))

    # ── MEMBERSHIP ────────────────────────────────────────────────────

    async def assign_member(
        self, team_id: UUID, employee_id: UUID
    ) -> TeamMemberInfo:
        """
        Assign an employee to this team.
        If the employee is already in another team, they are moved.
        Admin only.
        """
        # Verify team exists and is active
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))
        if not team.is_active:
            raise AuthorizationError("Cannot assign members to an inactive team")

        # Verify employee exists
        employee = await self.employee_repo.get_by_id(employee_id)
        if not employee:
            raise NotFoundError("Employee", str(employee_id))

        updated = await self.team_repo.assign_member(team_id, employee_id)

        logger.info(
            "Employee assigned to team",
            employee_id=str(employee_id),
            team_id=str(team_id),
        )

        return TeamMemberInfo(
            id=updated.id,
            employee_code=updated.employee_code,
            full_name=updated.full_name,
            email=updated.email,
            job_title=updated.job_title,
            department=updated.department.value,
            status=updated.status.value,
        )

    async def remove_member(self, team_id: UUID, employee_id: UUID) -> None:
        """
        Remove an employee from a team (set their team_id to NULL).
        Admin only.
        """
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        employee = await self.team_repo.remove_member(team_id, employee_id)
        if not employee:
            raise NotFoundError(
                "Employee in team",
                f"employee={employee_id} team={team_id}",
            )

        logger.info(
            "Employee removed from team",
            employee_id=str(employee_id),
            team_id=str(team_id),
        )

    # ── DASHBOARD ─────────────────────────────────────────────────────

    async def get_team_dashboard(
        self,
        team_id: UUID,
        requesting_user_employee_id: Optional[UUID],
        requesting_user_role: str,
    ) -> TeamDashboardResponse:
        """
        Team productivity dashboard metrics.

        RBAC:
        - Admin: can view any team
        - Manager: can only view the team they manage
        - Employee: cannot access (enforced at endpoint level)
        """
        team = await self.team_repo.get_by_id_with_relations(team_id)
        if not team:
            raise NotFoundError("Team", str(team_id))

        # Managers can only view their own team
        if requesting_user_role == "manager":
            if team.manager_id != requesting_user_employee_id:
                raise AuthorizationError(
                    "Managers can only view the dashboard of their own team"
                )

        today = date.today()
        members = await self.team_repo.get_members(team_id)
        member_ids = [m.id for m in members]

        if not member_ids:
            return TeamDashboardResponse(
                team_id=team_id,
                team_name=team.team_name,
                date=str(today),
                member_count=0,
                team_average_score=0.0,
                highest_score=0.0,
                lowest_score=0.0,
                total_productive_hours=0.0,
                members=[],
                score_distribution={
                    "excellent": 0, "good": 0,
                    "moderate": 0, "low": 0, "very_low": 0,
                },
            )

        # Fetch today's daily scores for all team members
        result = await self.session.execute(
            select(DailyScoreSummary).where(
                and_(
                    DailyScoreSummary.employee_id.in_(member_ids),
                    DailyScoreSummary.date == today,
                )
            )
        )
        summaries = result.scalars().all()

        # Build a lookup map: employee_id -> summary
        summary_map = {s.employee_id: s for s in summaries}

        # Build per-member data
        members_data = []
        scores = []
        total_productive_seconds = 0

        for member in members:
            summary = summary_map.get(member.id)
            score = summary.daily_score if summary else 0.0
            productive_seconds = summary.productive_seconds if summary else 0
            scores.append(score)
            total_productive_seconds += productive_seconds

            members_data.append({
                "employee_id": str(member.id),
                "name": member.full_name,
                "department": member.department.value,
                "score": score,
                "productive_hours": round(productive_seconds / 3600, 2),
                "idle_hours": round(
                    (summary.idle_seconds if summary else 0) / 3600, 2
                ),
                "top_applications": (
                    summary.top_applications if summary else None
                ),
            })

        # Sort members by score descending
        members_data.sort(key=lambda x: x["score"], reverse=True)

        avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
        highest = round(max(scores), 2) if scores else 0.0
        lowest = round(min(scores), 2) if scores else 0.0
        total_productive_hours = round(total_productive_seconds / 3600, 2)

        distribution = {
            "excellent": sum(1 for s in scores if s > 80),
            "good": sum(1 for s in scores if 61 <= s <= 80),
            "moderate": sum(1 for s in scores if 41 <= s <= 60),
            "low": sum(1 for s in scores if 21 <= s <= 40),
            "very_low": sum(1 for s in scores if s <= 20),
        }

        return TeamDashboardResponse(
            team_id=team_id,
            team_name=team.team_name,
            date=str(today),
            member_count=len(members),
            team_average_score=avg_score,
            highest_score=highest,
            lowest_score=lowest,
            total_productive_hours=total_productive_hours,
            members=members_data,
            score_distribution=distribution,
        )