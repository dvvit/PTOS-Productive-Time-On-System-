from pydantic import BaseModel, EmailStr
from typing import Optional
from uuid import UUID
from datetime import datetime
from app.models.employee import Department, EmploymentStatus


class EmployeeCreate(BaseModel):
    employee_code: str
    full_name: str
    email: EmailStr
    job_title: Optional[str] = None
    department: Department = Department.OTHER
    device_id: Optional[str] = None
    team_id: Optional[UUID] = None
    manager_id: Optional[UUID] = None
    notes: Optional[str] = None


class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[Department] = None
    status: Optional[EmploymentStatus] = None
    device_id: Optional[str] = None
    team_id: Optional[UUID] = None
    manager_id: Optional[UUID] = None
    notes: Optional[str] = None


class EmployeeResponse(BaseModel):
    id: UUID
    employee_code: str
    full_name: str
    email: str
    job_title: Optional[str]
    department: Department
    status: EmploymentStatus
    device_id: Optional[str]
    team_id: Optional[UUID]
    manager_id: Optional[UUID]
    user_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    # Realtime fields
    ptos_score: Optional[float] = 0.0
    realtime_status: Optional[str] = "Offline"
    current_app: Optional[str] = "None"
    last_active_time: Optional[datetime] = None

    model_config = {"from_attributes": True}


class EmployeeListResponse(BaseModel):
    items: list[EmployeeResponse]
    total: int
    page: int
    page_size: int
    total_pages: int