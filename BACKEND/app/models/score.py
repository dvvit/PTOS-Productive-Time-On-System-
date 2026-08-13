from __future__ import annotations
import uuid
import enum
from datetime import datetime, date
from typing import Optional, TYPE_CHECKING
from sqlalchemy import (
    String, Float, Integer, Date, DateTime, ForeignKey,
    Enum as SAEnum, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.employee import Employee


class ScoreType(str, enum.Enum):
    REALTIME = "realtime"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class ProductivityScore(UUIDMixin, TimestampMixin, Base):
    """
    Every calculated score is stored here.
    This is a hypertable partitioned by calculated_at.
    
    Score ranges: 0-100
    - 0-30: Low productivity
    - 31-60: Moderate productivity  
    - 61-80: Good productivity
    - 81-100: Excellent productivity
    """
    __tablename__ = "productivity_scores"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    score: Mapped[float] = mapped_column(Float, nullable=False)
    score_type: Mapped[ScoreType] = mapped_column(
        SAEnum(ScoreType, name="score_type_enum"),
        nullable=False,
        default=ScoreType.REALTIME,
    )
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    # Time window this score covers
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Score breakdown for transparency
    productive_seconds: Mapped[int] = mapped_column(Integer, default=0)
    neutral_seconds: Mapped[int] = mapped_column(Integer, default=0)
    unproductive_seconds: Mapped[int] = mapped_column(Integer, default=0)
    idle_seconds: Mapped[int] = mapped_column(Integer, default=0)
    total_tracked_seconds: Mapped[int] = mapped_column(Integer, default=0)

    # Detailed breakdown stored as JSON (app scores, browser scores, etc.)
    breakdown: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    employee: Mapped["Employee"] = relationship("Employee", back_populates="scores")

    __table_args__ = (
        Index("ix_scores_employee_type_time", "employee_id", "score_type", "calculated_at"),
    )


class DailyScoreSummary(UUIDMixin, TimestampMixin, Base):
    """
    One row per employee per day.
    Pre-computed daily aggregate — faster for dashboard queries than
    recalculating from raw activity every time.
    """
    __tablename__ = "daily_score_summaries"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    daily_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_active_seconds: Mapped[int] = mapped_column(Integer, default=0)
    productive_seconds: Mapped[int] = mapped_column(Integer, default=0)
    neutral_seconds: Mapped[int] = mapped_column(Integer, default=0)
    unproductive_seconds: Mapped[int] = mapped_column(Integer, default=0)
    idle_seconds: Mapped[int] = mapped_column(Integer, default=0)

    # Top apps used that day
    top_applications: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    # Top domains visited
    top_domains: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    employee: Mapped["Employee"] = relationship("Employee", back_populates="daily_summaries")

    __table_args__ = (
        # One summary per employee per day
        UniqueConstraint("employee_id", "date", name="uq_daily_summary_employee_date"),
        Index("ix_daily_summary_date", "date"),
    )


class MonthlyScoreSummary(UUIDMixin, TimestampMixin, Base):
    """Monthly aggregate of daily scores."""
    __tablename__ = "monthly_score_summaries"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-12

    average_daily_score: Mapped[float] = mapped_column(Float, default=0.0)
    highest_daily_score: Mapped[float] = mapped_column(Float, default=0.0)
    lowest_daily_score: Mapped[float] = mapped_column(Float, default=0.0)
    total_productive_hours: Mapped[float] = mapped_column(Float, default=0.0)
    total_working_days: Mapped[int] = mapped_column(Integer, default=0)
    days_above_threshold: Mapped[int] = mapped_column(Integer, default=0)

    employee: Mapped["Employee"] = relationship("Employee")

    __table_args__ = (
        UniqueConstraint("employee_id", "year", "month", name="uq_monthly_employee_year_month"),
    )