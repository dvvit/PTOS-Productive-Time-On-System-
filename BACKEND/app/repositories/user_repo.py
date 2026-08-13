from typing import Optional, List
from uuid import UUID
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.base import BaseRepository
from app.models.user import User, UserRole


class UserRepository(BaseRepository[User]):
    """User-specific database operations."""

    def __init__(self, session: AsyncSession):
        super().__init__(User, session)

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(User.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(User.username == username.lower())
        )
        return result.scalar_one_or_none()

    async def get_by_email_or_username(self, identifier: str) -> Optional[User]:
        """Used for login — accept either email or username."""
        result = await self.session.execute(
            select(User).where(
                or_(
                    User.email == identifier.lower(),
                    User.username == identifier.lower()
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_by_role(self, role: UserRole) -> List[User]:
        result = await self.session.execute(
            select(User).where(User.role == role, User.is_active == True)
        )
        return list(result.scalars().all())

    async def email_exists(self, email: str, exclude_id: Optional[UUID] = None) -> bool:
        query = select(User).where(User.email == email.lower())
        if exclude_id:
            query = query.where(User.id != exclude_id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none() is not None

    async def deactivate(self, user_id: UUID) -> Optional[User]:
        return await self.update(user_id, {"is_active": False})