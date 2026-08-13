import uuid
import enum
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Enum as SAEnum, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.team import Team
    from app.models.activity import ActivityLog
    from app.models.score import ProductivityScore, DailyScoreSummary


class EmploymentStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ON_LEAVE = "on_leave"
    TERMINATED = "terminated"


class Department(str, enum.Enum):
    ENGINEERING = "engineering"
    DESIGN = "design"
    MARKETING = "marketing"
    SALES = "sales"
    HR = "hr"
    FINANCE = "finance"
    OPERATIONS = "operations"
    MANAGEMENT = "management"
    OTHER = "other"


class Employee(BaseModel):
    """
    The person being tracked.

    FK relationships touching multiple paths:

    employees <-> teams:
      Employee.team_id    -> teams.id       (membership)
      Team.manager_id     -> employees.id   (management)
    Both paths exist so every relationship crossing these tables
    needs explicit foreign_keys= to avoid AmbiguousForeignKeysError.

    employees -> employees (self-referential):
      Employee.manager_id -> employees.id
    Needs remote_side= + foreign_keys= to distinguish parent/child.
    """
    __tablename__ = "employees"

    employee_code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    job_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    department: Mapped[Department] = mapped_column(
        SAEnum(Department, name="department_enum"),
        nullable=False,
        default=Department.OTHER,
    )
    status: Mapped[EmploymentStatus] = mapped_column(
        SAEnum(EmploymentStatus, name="employment_status_enum"),
        nullable=False,
        default=EmploymentStatus.ACTIVE,
    )
    device_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, index=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # FK to users — Employee owns this side of the one-to-one
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        index=True,
    )

    # FK to teams — which team this employee belongs to
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("teams.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Self-referential FK — direct line manager (also an employee)
    manager_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ─────────────────────────────────────────────────

    user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="employee",
    )

    # Team this employee belongs to
    team: Mapped[Optional["Team"]] = relationship(
        "Team",
        foreign_keys=[team_id],
        back_populates="members",
    )

    # The team this employee manages (back-ref from Team.manager_id)
    # uselist=False — one employee manages at most one team
    managed_team: Mapped[Optional["Team"]] = relationship(
        "Team",
        foreign_keys="Team.manager_id",
        back_populates="manager",
        uselist=False,
    )

    # Self-referential: direct line manager
    manager: Mapped[Optional["Employee"]] = relationship(
        "Employee",
        foreign_keys=[manager_id],
        remote_side="Employee.id",
        back_populates="direct_reports",
    )
    direct_reports: Mapped[List["Employee"]] = relationship(
        "Employee",
        foreign_keys=[manager_id],
        back_populates="manager",
    )

    activity_logs: Mapped[List["ActivityLog"]] = relationship(
        "ActivityLog",
        back_populates="employee",
        lazy="dynamic",
    )
    scores: Mapped[List["ProductivityScore"]] = relationship(
        "ProductivityScore",
        back_populates="employee",
        lazy="dynamic",
    )
    daily_summaries: Mapped[List["DailyScoreSummary"]] = relationship(
        "DailyScoreSummary",
        back_populates="employee",
        lazy="dynamic",
    )

    __table_args__ = (
        Index("ix_employees_team_status", "team_id", "status"),
        Index("ix_employees_dept_status", "department", "status"),
    )

    def __repr__(self) -> str:
        return f"<Employee {self.employee_code} - {self.full_name}>"