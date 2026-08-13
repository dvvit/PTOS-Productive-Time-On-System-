from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies.db import get_db
from app.dependencies.auth import (
    require_admin,
    require_admin_or_manager,
    get_current_user,
)
from app.schemas.team import (
    TeamCreate, TeamUpdate,
    TeamResponse, TeamDetailResponse,
    TeamListResponse, TeamMemberInfo,
    TeamDashboardResponse,
)
from app.services.team_service import TeamService
from app.models.user import User, UserRole
from app.core.exceptions import AuthorizationError

router = APIRouter(prefix="/teams", tags=["Teams"])


# ── Helper ─────────────────────────────────────────────────────────────

async def _get_requesting_employee_id(
    current_user: User,
    db: AsyncSession,
) -> Optional[UUID]:
    """
    Look up the employee record linked to the current user.
    Returns None if the user has no linked employee (e.g. a pure admin).
    Used to enforce manager-level RBAC in the service layer.
    """
    from sqlalchemy import select
    from app.models.employee import Employee

    result = await db.execute(
        select(Employee.id).where(Employee.user_id == current_user.id)
    )
    employee_id = result.scalar_one_or_none()
    return employee_id


# ── LIST ───────────────────────────────────────────────────────────────

@router.get(
    "",
    response_model=TeamListResponse,
    summary="List all teams",
    description=(
        "Returns a paginated list of all active teams with member counts. "
        "**Admin and Manager access only.**"
    ),
)
async def list_teams(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    active_only: bool = Query(True, description="Filter to active teams only"),
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    return await service.list_teams(page, page_size, active_only)


# ── CREATE ─────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=TeamDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new team",
    description="Create a team and optionally assign a manager. **Admin only.**",
)
async def create_team(
    data: TeamCreate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    return await service.create_team(data)


# ── GET SINGLE ─────────────────────────────────────────────────────────

@router.get(
    "/{team_id}",
    response_model=TeamDetailResponse,
    summary="Get team details",
    description=(
        "Get full details of a team including its members. "
        "**Admin and Manager access.** "
        "Employees can only view their own team."
    ),
)
async def get_team(
    team_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)

    # Employees can only view their own team
    if current_user.role == UserRole.EMPLOYEE:
        employee_id = await _get_requesting_employee_id(current_user, db)
        if employee_id:
            from sqlalchemy import select
            from app.models.employee import Employee
            result = await db.execute(
                select(Employee.team_id).where(Employee.id == employee_id)
            )
            their_team_id = result.scalar_one_or_none()
            if their_team_id != team_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employees can only view their own team",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No employee record linked to this account",
            )

    return await service.get_team(team_id)


# ── UPDATE ─────────────────────────────────────────────────────────────

@router.patch(
    "/{team_id}",
    response_model=TeamDetailResponse,
    summary="Update team",
    description="Update team name, description, department, or manager. **Admin only.**",
)
async def update_team(
    team_id: UUID,
    data: TeamUpdate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    return await service.update_team(team_id, data)


# ── DEACTIVATE ─────────────────────────────────────────────────────────

@router.delete(
    "/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate team",
    description=(
        "Soft-deletes a team by marking it inactive. "
        "Employees are NOT removed — their team_id is preserved for history. "
        "**Admin only.**"
    ),
)
async def deactivate_team(
    team_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    await service.deactivate_team(team_id)


# ── MEMBERS ────────────────────────────────────────────────────────────

@router.get(
    "/{team_id}/members",
    response_model=list[TeamMemberInfo],
    summary="Get team members",
    description=(
        "List all active members of a team. "
        "**Admin and Manager access.** "
        "Employees can only view their own team members."
    ),
)
async def get_team_members(
    team_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Same RBAC as get_team — employees can only see their own team
    if current_user.role == UserRole.EMPLOYEE:
        employee_id = await _get_requesting_employee_id(current_user, db)
        if employee_id:
            from sqlalchemy import select
            from app.models.employee import Employee
            result = await db.execute(
                select(Employee.team_id).where(Employee.id == employee_id)
            )
            their_team_id = result.scalar_one_or_none()
            if their_team_id != team_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employees can only view their own team",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No employee record linked to this account",
            )

    service = TeamService(db)
    return await service.get_team_members(team_id)


@router.post(
    "/{team_id}/members/{employee_id}",
    response_model=TeamMemberInfo,
    status_code=status.HTTP_200_OK,
    summary="Assign employee to team",
    description=(
        "Assign an employee to this team. "
        "If they belong to another team they will be moved. "
        "**Admin only.**"
    ),
)
async def assign_member(
    team_id: UUID,
    employee_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    return await service.assign_member(team_id, employee_id)


@router.delete(
    "/{team_id}/members/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove employee from team",
    description="Remove an employee from this team (sets their team to none). **Admin only.**",
)
async def remove_member(
    team_id: UUID,
    employee_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = TeamService(db)
    await service.remove_member(team_id, employee_id)


# ── DASHBOARD ──────────────────────────────────────────────────────────

@router.get(
    "/{team_id}/dashboard",
    response_model=TeamDashboardResponse,
    summary="Team productivity dashboard",
    description=(
        "Returns today's productivity metrics for all team members. "
        "**Admin** can view any team. "
        "**Manager** can only view their own team. "
        "**Employees** cannot access this endpoint."
    ),
)
async def get_team_dashboard(
    team_id: UUID,
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    # Employees are already blocked by require_admin_or_manager.
    # Manager restriction (own team only) is enforced inside the service.
    employee_id = await _get_requesting_employee_id(current_user, db)

    service = TeamService(db)
    return await service.get_team_dashboard(
        team_id=team_id,
        requesting_user_employee_id=employee_id,
        requesting_user_role=current_user.role.value,
    )