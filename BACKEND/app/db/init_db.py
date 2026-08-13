import asyncio
from sqlalchemy import text
from app.db.session import engine, AsyncSessionLocal
from app.db.base import Base
from app.core.logging import get_logger
from app.core.security import hash_password

logger = get_logger(__name__)

# ── Import all models so Base.metadata knows about them ───────────────
# Every model must be imported here before create_all() is called.
# If a model is missing, its table will not be created.
from app.models.user import User, UserRole
from app.models.employee import Employee
from app.models.team import Team
from app.models.activity import ActivityLog, BrowserActivity, AppUsage, IdleTime
from app.models.score import ProductivityScore, DailyScoreSummary, MonthlyScoreSummary
from app.models.alert import Alert
from app.models.audit import AuditLog


async def create_timescale_hypertables(session) -> None:
    """
    Convert regular PostgreSQL tables into TimescaleDB hypertables.

    Why hypertables?
    TimescaleDB partitions time-series data into chunks by time.
    A query like "get all activity for the last 7 days" only scans
    the relevant chunks instead of the entire table — orders of
    magnitude faster at scale.

    Why SAVEPOINTs?
    Each create_hypertable() call runs inside its own savepoint.
    If one fails (e.g. table already a hypertable, or has existing
    rows with the wrong partitioning), we roll back only that
    savepoint and continue with the rest. Without savepoints, a
    single failure aborts the entire transaction and all subsequent
    hypertable calls are skipped.
    """
    hypertable_configs = [
        # (table_name,           time_column,    chunk_interval)
        ("activity_logs",        "timestamp",    "1 day"),
        ("browser_activities",   "timestamp",    "1 day"),
        ("app_usages",           "timestamp",    "1 day"),
        ("idle_times",           "start_time",   "1 day"),
        ("productivity_scores",  "calculated_at","1 week"),
        ("daily_score_summaries","date",         "1 month"),
        ("audit_logs",           "created_at",   "1 week"),
    ]

    for table_name, time_col, chunk_interval in hypertable_configs:
        savepoint = f"sp_{table_name}"
        try:
            await session.execute(text(f"SAVEPOINT {savepoint}"))
            await session.execute(text(f"""
                SELECT create_hypertable(
                    '{table_name}',
                    '{time_col}',
                    chunk_time_interval => INTERVAL '{chunk_interval}',
                    if_not_exists => TRUE
                );
            """))
            await session.execute(text(f"RELEASE SAVEPOINT {savepoint}"))
            logger.info("Hypertable created/verified", table=table_name)
        except Exception as e:
            # Roll back only this one savepoint, not the whole transaction
            await session.execute(text(f"ROLLBACK TO SAVEPOINT {savepoint}"))
            await session.execute(text(f"RELEASE SAVEPOINT {savepoint}"))
            logger.warning(
                "Hypertable setup skipped",
                table=table_name,
                error=str(e)[:120],
            )

    await session.commit()


async def create_initial_admin(session) -> None:
    """
    Seed the database with a default admin user if no users exist.

    This ensures there is always at least one admin account to log
    in with on first boot. Change the password immediately after
    first login.

    Note: User has NO employee_id column — that FK lives on Employee.
    See models/user.py and models/employee.py for the relationship design.
    """
    result = await session.execute(text("SELECT COUNT(*) FROM users"))
    count = result.scalar()

    if count == 0:
        admin = User(
            email="admin@ptos.internal",
            username="system_admin",
            hashed_password=hash_password("ChangeMe123!"),
            role=UserRole.ADMIN,
            is_active=True,
            is_verified=True,
            full_name="System Administrator",
            # No employee_id here — that column does not exist on User.
            # The User <-> Employee link is owned by Employee.user_id.
        )
        session.add(admin)
        await session.commit()
        logger.warning(
            "Default admin created — CHANGE THIS PASSWORD IMMEDIATELY",
            email="admin@ptos.internal",
            default_password="ChangeMe123!",
        )
    else:
        logger.info("Admin user already exists, skipping seed")


async def init_db() -> None:
    """
    Full database initialization sequence run at application startup.

    Order matters:
    1. Enable extensions first — TimescaleDB must exist before any
       hypertable calls, and uuid-ossp before any UUID defaults fire.
    2. create_all() creates all tables defined in the imported models.
    3. Hypertables are applied after tables exist.
    4. Seed data (admin user) is inserted last.
    """
    logger.info("Starting database initialization...")

    # ── Step 1 & 2: Extensions + Tables ──────────────────────────────
    # engine.begin() gives a raw connection — needed for DDL statements
    # like CREATE EXTENSION and CREATE TABLE which cannot run inside
    # a regular ORM session.
    async with engine.begin() as conn:
        await conn.execute(
            text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;")
        )
        await conn.execute(
            text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
        )
        # create_all() compares current DB schema to ORM metadata
        # and creates any missing tables. It never drops or modifies
        # existing tables — safe to call on every startup.
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Extensions enabled and all tables created")

    # ── Step 3 & 4: Hypertables + Seed data ──────────────────────────
    # These use an ORM session (AsyncSessionLocal) because they need
    # transaction control (SAVEPOINTs, commit, rollback).
    async with AsyncSessionLocal() as session:
        await create_timescale_hypertables(session)
        await create_initial_admin(session)

    logger.info("Database initialization complete ✓")