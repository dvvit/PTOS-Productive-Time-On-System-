import uuid
import enum
from datetime import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import (
    String, Integer, Float, Boolean, Enum as SAEnum,
    ForeignKey, DateTime, Text, Index, BigInteger
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.employee import Employee


class ActivityCategory(str, enum.Enum):
    """
    How we classify each activity for scoring:
    - PRODUCTIVE: directly work-related (IDE, project management, docs)
    - NEUTRAL: work-adjacent but not directly productive (email, calendar)
    - UNPRODUCTIVE: non-work related (social media, gaming, streaming)
    - IDLE: no activity detected
    """
    PRODUCTIVE = "productive"
    NEUTRAL = "neutral"
    UNPRODUCTIVE = "unproductive"
    IDLE = "idle"
    UNKNOWN = "unknown"


class ActivityLog(UUIDMixin, TimestampMixin, Base):
    """
    Core time-series table.
    
    Every event from the laptop agent lands here.
    This table WILL be converted to a TimescaleDB hypertable,
    partitioned by 'timestamp' in daily chunks.
    
    High-volume table: expect millions of rows per month for a large org.
    TimescaleDB handles this efficiently through chunking.
    """
    __tablename__ = "activity_logs"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # When this activity happened (used as hypertable partition key)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    # What was active: application name
    application_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    window_title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Duration in seconds for this activity record
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Scoring classification
    category: Mapped[ActivityCategory] = mapped_column(
        SAEnum(ActivityCategory, name="activity_category_enum"),
        nullable=False,
        default=ActivityCategory.UNKNOWN,
    )

    # Was the user actively interacting (mouse/keyboard)?
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Raw event metadata from the agent (flexible JSONB)
    activity_metadata: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Relationship
    employee: Mapped["Employee"] = relationship("Employee", back_populates="activity_logs")

    __table_args__ = (
        # Composite index: get all activity for an employee in a time range
        Index("ix_activity_employee_timestamp", "employee_id", "timestamp"),
        # Index for category-based queries (how much productive time?)
        Index("ix_activity_category_timestamp", "category", "timestamp"),
    )


class BrowserActivity(UUIDMixin, TimestampMixin, Base):
    """
    Browser-specific activity tracking.
    Tracks URLs visited, time spent, and classifies them.
    Also becomes a TimescaleDB hypertable.
    """
    __tablename__ = "browser_activities"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    page_title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    browser_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[ActivityCategory] = mapped_column(
        SAEnum(ActivityCategory, name="activity_category_enum"),
        nullable=False,
        default=ActivityCategory.UNKNOWN,
    )
    is_active_tab: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    employee: Mapped["Employee"] = relationship("Employee")

    __table_args__ = (
        Index("ix_browser_employee_timestamp", "employee_id", "timestamp"),
        Index("ix_browser_domain_timestamp", "domain", "timestamp"),
    )


class AppUsage(UUIDMixin, TimestampMixin, Base):
    """
    Aggregated application usage per employee per day.
    Pre-aggregated to speed up daily report queries.
    """
    __tablename__ = "app_usages"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    application_name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    active_duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    category: Mapped[ActivityCategory] = mapped_column(
        SAEnum(ActivityCategory, name="activity_category_enum"),
        nullable=False,
        default=ActivityCategory.UNKNOWN,
    )
    launch_count: Mapped[int] = mapped_column(Integer, default=1)

    employee: Mapped["Employee"] = relationship("Employee")

    __table_args__ = (
        Index("ix_app_usage_employee_timestamp", "employee_id", "timestamp"),
    )


class IdleTime(UUIDMixin, TimestampMixin, Base):
    """
    Records when an employee was idle (no keyboard/mouse activity).
    Used to penalize score for extended idle periods.
    """
    __tablename__ = "idle_times"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    end_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    employee: Mapped["Employee"] = relationship("Employee")

    __table_args__ = (
        Index("ix_idle_employee_start", "employee_id", "start_time"),
    )