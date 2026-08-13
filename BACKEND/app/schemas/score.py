from pydantic import BaseModel
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime, date
from app.models.score import ScoreType


class ScoreResponse(BaseModel):
    """Score visible to admins/managers only."""
    id: UUID
    employee_id: UUID
    score: float
    score_type: ScoreType
    calculated_at: datetime
    period_start: datetime
    period_end: datetime
    productive_seconds: int
    neutral_seconds: int
    unproductive_seconds: int
    idle_seconds: int
    total_tracked_seconds: int
    breakdown: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}

    @property
    def productive_percentage(self) -> float:
        if self.total_tracked_seconds == 0:
            return 0.0
        return round((self.productive_seconds / self.total_tracked_seconds) * 100, 2)


class DailyScoreResponse(BaseModel):
    """Daily summary for dashboard."""
    id: UUID
    employee_id: UUID
    date: date
    daily_score: float
    total_active_seconds: int
    productive_seconds: int
    neutral_seconds: int
    unproductive_seconds: int
    idle_seconds: int
    top_applications: Optional[Dict[str, Any]] = None
    top_domains: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class MonthlyScoreResponse(BaseModel):
    id: UUID
    employee_id: UUID
    year: int
    month: int
    average_daily_score: float
    highest_daily_score: float
    lowest_daily_score: float
    total_productive_hours: float
    total_working_days: int
    days_above_threshold: int

    model_config = {"from_attributes": True}


class TeamScoreResponse(BaseModel):
    """Aggregated team scores for manager dashboard."""
    team_id: UUID
    team_name: str
    average_score: float
    highest_score: float
    lowest_score: float
    total_members: int
    date: date