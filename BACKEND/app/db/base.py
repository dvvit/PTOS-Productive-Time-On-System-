import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy models.
    
    Every model that inherits from this automatically gets:
    - id: UUID primary key (more secure than sequential integers)
    - created_at: auto-set when record is created
    - updated_at: auto-updated whenever record changes
    
    We use mapped_column with Mapped[] for type-safe ORM (SQLAlchemy 2.0 style).
    """
    pass


class TimestampMixin:
    """
    Mixin that adds created_at and updated_at to any model.
    
    server_default=func.now() means PostgreSQL sets this, not Python.
    This is important because it uses the DB server's clock (consistent).
    onupdate=func.now() means PostgreSQL auto-updates this on every UPDATE.
    """
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDMixin:
    """
    Mixin that adds a UUID primary key.
    
    UUID primary keys:
    - Cannot be guessed/enumerated by attackers (unlike 1, 2, 3...)
    - Can be generated on the client before inserting
    - Safe to expose in URLs
    """
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )


class BaseModel(UUIDMixin, TimestampMixin, Base):
    """
    Concrete base model with UUID PK + timestamps.
    Most models will inherit from this.
    """
    __abstract__ = True  # SQLAlchemy won't create a table for this