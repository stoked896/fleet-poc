import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.anomalies.models import Anomaly
from app.modules.anomalies.schemas import AnomalyRead
from app.modules.vehicles.models import Vehicle
from app.timeutils import dt_to_ms, ms_to_dt

MAX_LIMIT = 100


async def list_anomalies(
    session: AsyncSession,
    vehicle_id: uuid.UUID | None = None,
    start_ts: int | None = None,
    end_ts: int | None = None,
    limit: int = 10,
) -> Sequence[AnomalyRead]:
    """Recent anomalies, newest first. Optional vehicle + epoch-ms time-range filters."""
    limit = max(1, min(limit, MAX_LIMIT))
    stmt = (
        select(Anomaly, Vehicle.external_id)
        .join(Vehicle, Vehicle.id == Anomaly.vehicle_id)
        .order_by(Anomaly.timestamp.desc())
        .limit(limit)
    )
    if vehicle_id is not None:
        stmt = stmt.where(Anomaly.vehicle_id == vehicle_id)
    if start_ts is not None:
        stmt = stmt.where(Anomaly.timestamp >= ms_to_dt(start_ts))
    if end_ts is not None:
        stmt = stmt.where(Anomaly.timestamp <= ms_to_dt(end_ts))

    result = await session.execute(stmt)
    return [
        AnomalyRead(
            id=anomaly.id,
            vehicle_id=anomaly.vehicle_id,
            external_id=external_id,
            type=anomaly.type,
            timestamp=dt_to_ms(anomaly.timestamp),
            detail=anomaly.detail,
        )
        for anomaly, external_id in result.all()
    ]
