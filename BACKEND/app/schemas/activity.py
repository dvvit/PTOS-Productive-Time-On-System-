from pydantic import BaseModel, field_validator
from typing import Optional, Any, Dict
from uuid import UUID
from datetime import datetime
from app.models.activity import ActivityCategory


class ActivityLogIngest(BaseModel):
    """
    What the laptop agent sends to report activity.
    device_id identifies which employee this belongs to.
    """
    device_id: str
    timestamp: datetime
    application_name: Optional[str] = None
    window_title: Optional[str] = None
    duration_seconds: int = 0
    is_active: bool = True
    metadata: Optional[Dict[str, Any]] = None

    @field_validator("duration_seconds")
    @classmethod
    def duration_positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Duration cannot be negative")
        if v > 86400:  # More than 24 hours makes no sense
            raise ValueError("Duration cannot exceed 86400 seconds")
        return v


class BrowserActivityIngest(BaseModel):
    """Browser extension sends this."""
    device_id: str
    timestamp: datetime
    url: Optional[str] = None
    domain: Optional[str] = None
    page_title: Optional[str] = None
    duration_seconds: int = 0
    browser_name: Optional[str] = None
    is_active_tab: bool = True


class BulkActivityIngest(BaseModel):
    """
    Agent sends a batch of events (e.g., every 60 seconds).
    More efficient than one HTTP request per event.
    """
    device_id: str
    activities: list[ActivityLogIngest]
    browser_activities: list[BrowserActivityIngest] = []


class IdleTimeIngest(BaseModel):
    device_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_seconds: int = 0
    reason: Optional[str] = None


class ActivityResponse(BaseModel):
    id: UUID
    employee_id: UUID
    timestamp: datetime
    application_name: Optional[str]
    duration_seconds: int
    category: ActivityCategory
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}