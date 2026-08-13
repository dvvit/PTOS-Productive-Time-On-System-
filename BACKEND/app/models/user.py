import uuid
import enum
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Boolean, Enum as SAEnum, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import BaseModel

if TYPE_CHECKING:
    from app.models.employee import Employee
    from app.models.audit import AuditLog


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"


class User(BaseModel):
    """
    Authentication entity. Owns credentials and role.

    Relationship design:
    - User has NO foreign key to Employee.
    - Employee owns the FK (user_id -> users.id).
    - User.employee is a back-reference populated by SQLAlchemy
      via Employee.user, so direction is ONETOMANY on User side
      (uselist=False makes it act as one-to-one).

    This avoids the circular FK problem where both tables point at
    each other and SQLAlchemy cannot determine relationship direction.
    """
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    username: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role_enum"),
        nullable=False,
        default=UserRole.EMPLOYEE,
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # No FK column here — Employee owns the FK, not User.
    # SQLAlchemy resolves this as ONETOMANY (User → many Employees)
    # but uselist=False enforces the one-to-one contract at the ORM level.
    employee: Mapped[Optional["Employee"]] = relationship(
        "Employee",
        back_populates="user",
        uselist=False,
        lazy="select",
    )

    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="user",
        lazy="dynamic",
    )

    __table_args__ = (
        Index("ix_users_role_active", "role", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"