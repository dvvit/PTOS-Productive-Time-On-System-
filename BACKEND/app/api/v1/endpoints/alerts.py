from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.dependencies.db import get_db
from app.dependencies.auth import require_admin_or_manager
from app.models.user import User
from app.models.alert import Alert, AlertSeverity
from datetime import datetime, timezone

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("")
async def list_alerts(
    resolved: bool = Query(False),
    severity: str = Query(None),
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """List all alerts. RESTRICTED: Admin and Manager only."""
    query = select(Alert).where(Alert.is_resolved == resolved)
    if severity:
        query = query.where(Alert.severity == severity)
    query = query.order_by(Alert.triggered_at.desc()).limit(100)
    result = await db.execute(query)
    alerts = result.scalars().all()
    return [
        {
            "id": str(a.id),
            "employee_id": str(a.employee_id),
            "type": a.alert_type.value,
            "severity": a.severity.value,
            "title": a.title,
            "message": a.message,
            "triggered_at": a.triggered_at.isoformat(),
            "is_resolved": a.is_resolved,
        }
        for a in alerts
    ]


@router.patch("/{alert_id}/resolve", status_code=200)
async def resolve_alert(
    alert_id: UUID,
    current_user: User = Depends(require_admin_or_manager),
    db: AsyncSession = Depends(get_db),
):
    """Mark an alert as resolved."""
    result = await db.execute(select(Alert).where(Alert.id == alert_id))
    alert = result.scalar_one_or_none()
    if not alert:
        from app.core.exceptions import raise_not_found
        raise_not_found("Alert", str(alert_id))

    alert.is_resolved = True
    alert.resolved_at = datetime.now(timezone.utc)
    alert.resolved_by_id = current_user.id
    await db.flush()

    return {"id": str(alert.id), "resolved": True}