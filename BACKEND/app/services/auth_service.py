from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.user_repo import UserRepository
from app.schemas.auth import LoginRequest, TokenResponse
from app.core.security import (
    verify_password, create_access_token, create_refresh_token,
    decode_token, hash_password
)
from app.core.exceptions import AuthenticationError
from app.core.config import settings
from app.core.logging import get_logger
from app.models.user import User

logger = get_logger(__name__)


class AuthService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repo = UserRepository(session)

    async def _get_employee_id(self, user: User) -> Optional[str]:
        """
        Retrieve the employee ID linked to this user, if any.

        employee_id no longer lives on User — it lives on Employee.user_id.
        So we load the Employee record that has user_id == this user's id.

        We use a fresh query rather than user.employee (lazy relationship)
        because lazy loading doesn't work in async SQLAlchemy without
        explicit eager loading. A direct query is the safest approach.
        """
        from sqlalchemy import select
        from app.models.employee import Employee

        result = await self.session.execute(
            select(Employee.id).where(Employee.user_id == user.id)
        )
        employee_id = result.scalar_one_or_none()
        return str(employee_id) if employee_id else None

    async def login(self, credentials: LoginRequest) -> TokenResponse:
        """
        Authenticate user and return JWT tokens.

        Security note: identical error message for 'not found' and
        'wrong password' prevents user enumeration attacks.
        """
        user = await self.user_repo.get_by_email(credentials.email)

        if not user or not verify_password(credentials.password, user.hashed_password):
            logger.warning("Failed login attempt", email=credentials.email)
            raise AuthenticationError("Invalid email or password")

        if not user.is_active:
            raise AuthenticationError("Account is deactivated")

        #Look up employee_id via Employee table, not user.employee_id
        employee_id = await self._get_employee_id(user)

        access_token = create_access_token(
            subject=str(user.id),
            role=user.role.value,
            employee_id=employee_id,
        )
        refresh_token = create_refresh_token(subject=str(user.id))

        logger.info("User logged in", user_id=str(user.id), role=user.role.value)

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            role=user.role.value,
            user_id=str(user.id),
        )

    async def refresh_access_token(self, refresh_token: str) -> TokenResponse:
        """Use a refresh token to get a new access token."""
        payload = decode_token(refresh_token)

        if payload.get("type") != "refresh":
            raise AuthenticationError("Invalid token type")

        user_id = payload.get("sub")
        user = await self.user_repo.get_by_id(user_id)

        if not user or not user.is_active:
            raise AuthenticationError("User not found or inactive")

        #Same fix here — look up employee_id via Employee table
        employee_id = await self._get_employee_id(user)

        new_access = create_access_token(
            subject=str(user.id),
            role=user.role.value,
            employee_id=employee_id,
        )
        new_refresh = create_refresh_token(subject=str(user.id))

        return TokenResponse(
            access_token=new_access,
            refresh_token=new_refresh,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            role=user.role.value,
            user_id=str(user.id),
        )