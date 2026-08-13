import uuid
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Text, ForeignKey, Boolean, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import BaseModel

if TYPE_CHECKING:
    from app.models.employee import Employee


class Team(BaseModel):
    """
    A team groups employees together under a manager.

    Relationship design:
    ─────────────────────────────────────────────────────────────
    Team.manager_id  -> employees.id   (who manages this team)
    Employee.team_id -> teams.id       (which team employee is in)

    Two FK paths exist between 'teams' and 'employees':
      1. Team.manager_id  -> employees.id
      2. Employee.team_id -> teams.id

    Every relationship crossing these two tables MUST specify
    foreign_keys= explicitly to avoid AmbiguousForeignKeysError.
    ─────────────────────────────────────────────────────────────
    """
    __tablename__ = "teams"

    team_name: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Which employee manages this team
    manager_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ── Relationships ─────────────────────────────────────────────────

    # The employee who manages this team
    # foreign_keys= required — multiple FK paths between teams & employees
    manager: Mapped[Optional["Employee"]] = relationship(
        "Employee",
        foreign_keys=[manager_id],
        back_populates="managed_team",
    )

    # All employees belonging to this team
    # primaryjoin + foreign_keys= make the join path unambiguous
    members: Mapped[List["Employee"]] = relationship(
        "Employee",
        primaryjoin="Employee.team_id == Team.id",
        foreign_keys="Employee.team_id",
        back_populates="team",
    )

    __table_args__ = (
        Index("ix_teams_active", "is_active"),
        Index("ix_teams_manager", "manager_id"),
    )

    def __repr__(self) -> str:
        return f"<Team {self.team_name}>"