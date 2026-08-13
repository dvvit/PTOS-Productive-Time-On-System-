from pydantic import BaseModel, field_validator
from typing import Optional, List
from uuid import UUID
from datetime import datetime


class TeamCreate(BaseModel):
    """Request body for creating a new team. Admin only."""
    team_name: str
    description: Optional[str] = None
    department: Optional[str] = None
    manager_id: Optional[UUID] = None

    @field_validator("team_name")
    @classmethod
    def team_name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("team_name cannot be empty")
        if len(v) < 2:
            raise ValueError("team_name must be at least 2 characters")
        return v


class TeamUpdate(BaseModel):
    """Request body for updating a team. Admin only."""
    team_name: Optional[str] = None
    description: Optional[str] = None
    department: Optional[str] = None
    manager_id: Optional[UUID] = None
    is_active: Optional[bool] = None

    @field_validator("team_name")
    @classmethod
    def team_name_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("team_name cannot be empty")
        return v


class TeamManagerInfo(BaseModel):
    """Nested manager info inside TeamResponse."""
    id: UUID
    full_name: str
    email: str
    job_title: Optional[str] = None

    model_config = {"from_attributes": True}


class TeamMemberInfo(BaseModel):
    """Nested member info inside TeamDetailResponse."""
    id: UUID
    employee_code: str
    full_name: str
    email: str
    job_title: Optional[str] = None
    department: str
    status: str

    model_config = {"from_attributes": True}


class TeamResponse(BaseModel):
    """
    Standard team response — returned by list and single-get endpoints.
    Does not include full member list (use /members for that).
    """
    id: UUID
    team_name: str
    description: Optional[str] = None
    department: Optional[str] = None
    is_active: bool
    manager_id: Optional[UUID] = None
    manager: Optional[TeamManagerInfo] = None
    member_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TeamDetailResponse(TeamResponse):
    """
    Extended response including full member list.
    Returned by GET /teams/{team_id} and GET /teams/{team_id}/members.
    """
    members: List[TeamMemberInfo] = []


class TeamListResponse(BaseModel):
    """Paginated team list."""
    items: List[TeamResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TeamDashboardResponse(BaseModel):
    """
    Team dashboard metrics.
    Only visible to admins and the team's manager.
    """
    team_id: UUID
    team_name: str
    date: str
    member_count: int
    team_average_score: float
    highest_score: float
    lowest_score: float
    total_productive_hours: float
    members: List[dict]
    score_distribution: dict