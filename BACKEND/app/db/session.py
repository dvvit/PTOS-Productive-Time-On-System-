from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.pool import NullPool
from app.core.config import settings
from app.core.logging import get_logger
from typing import AsyncGenerator

logger = get_logger(__name__)


def create_engine() -> AsyncEngine:
    """
    Create the async SQLAlchemy engine.
    
    Why async? FastAPI is async-native. If we use sync DB calls,
    the event loop blocks and we lose all concurrency benefits.
    asyncpg is the async PostgreSQL driver.
    
    pool_size: number of DB connections kept open
    max_overflow: extra connections allowed beyond pool_size
    pool_pre_ping: test connections before using them (handles DB restarts)
    echo: log all SQL queries (only in development)
    """
    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=settings.is_development,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=3600,  # Recycle connections after 1 hour
    )
    logger.info("Database engine created", url=settings.POSTGRES_HOST)
    return engine


# Global engine instance
engine = create_engine()

# Session factory — call this to get a new session
# expire_on_commit=False means ORM objects don't expire after commit
# This is important in async code where we might access attributes after commit
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency that provides a database session per request.
    
    The 'async with' ensures the session is always closed, even on errors.
    This is the function used in FastAPI's Depends().
    
    Flow:
    1. Request comes in
    2. FastAPI calls this generator
    3. Session is created and yielded to the route handler
    4. Route handler does DB work
    5. After route completes (or errors), session is closed here
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()