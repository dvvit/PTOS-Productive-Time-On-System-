from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from passlib.context import CryptContext
from app.core.config import settings
from app.core.exceptions import AuthenticationError

# bcrypt context for hashing passwords
# bcrypt is slow by design — makes brute-force attacks expensive
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """
    Hash a plain text password using bcrypt.
    Never store plain passwords — always store the hash.
    """
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain password against a stored bcrypt hash.
    Returns True if they match, False otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str,
    role: str,
    employee_id: Optional[str] = None,
    extra_claims: Optional[Dict[str, Any]] = None
) -> str:
    """
    Create a JWT access token.
    
    The token contains:
    - sub: user ID (subject)
    - role: user's role (admin/manager/employee)
    - employee_id: linked employee record if exists
    - exp: expiration timestamp
    - iat: issued at timestamp
    - type: "access" (to distinguish from refresh tokens)
    """
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": str(subject),       # Subject — the user's UUID
        "role": role,               # Used for RBAC without DB lookup
        "iat": now,                 # Issued at
        "exp": expire,              # Expiration
        "type": "access",           # Token type
    }

    if employee_id:
        payload["employee_id"] = str(employee_id)

    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: str) -> str:
    """
    Create a longer-lived refresh token.
    Used to get new access tokens without re-logging in.
    Contains minimal claims — just enough to identify the user.
    """
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "type": "refresh",
    }

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Dict[str, Any]:
    """
    Decode and validate a JWT token.
    
    Raises AuthenticationError if:
    - Token is expired
    - Signature is invalid
    - Token is malformed
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        return payload
    except JWTError as e:
        raise AuthenticationError(f"Invalid token: {str(e)}")


def extract_user_id(token: str) -> str:
    """Extract user ID from token. Raises AuthenticationError if invalid."""
    payload = decode_token(token)
    user_id: Optional[str] = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Token missing subject claim")
    return user_id