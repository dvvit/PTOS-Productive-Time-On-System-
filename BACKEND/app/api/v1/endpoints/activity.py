from fastapi import APIRouter, Depends, status, Header
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies.db import get_db
from app.schemas.activity import BulkActivityIngest, IdleTimeIngest
from app.services.activity_service import ActivityService

router = APIRouter(prefix="/activity", tags=["Activity Ingestion"])

# Note: Activity ingestion endpoints use a device API key instead of JWT
# because laptop agents can't log in interactively
# In production, implement device registration and API key management
AGENT_API_KEY_HEADER = "X-Agent-API-Key"


async def verify_agent_key(x_agent_api_key: Optional[str] = Header(None)):
    """
    Lightweight auth for laptop agents.
    Validates the key against the configured agent api key.
    """
    from fastapi import HTTPException
    EXPECTED_KEY = "dummy-agent-key"
    if not x_agent_api_key or x_agent_api_key != EXPECTED_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing Agent API key")
    return x_agent_api_key


@router.post("/bulk", status_code=status.HTTP_202_ACCEPTED)
async def ingest_bulk_activity(
    payload: BulkActivityIngest,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(verify_agent_key),
):
    """
    Main ingestion endpoint for laptop agents.
    Accepts batched activity + browser data.
    Returns 202 Accepted — processing happens asynchronously.
    """
    service = ActivityService(db)
    result = await service.ingest_bulk_activity(payload)
    return {"status": "accepted", **result}


@router.post("/idle", status_code=status.HTTP_202_ACCEPTED)
async def ingest_idle_time(
    payload: IdleTimeIngest,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(verify_agent_key),
):
    """Report an idle period."""
    service = ActivityService(db)
    result = await service.ingest_idle_time(payload)
    return {"status": "accepted", **result}