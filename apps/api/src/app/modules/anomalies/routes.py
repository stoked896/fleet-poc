import uuid

from fastapi import APIRouter

from app.deps import SessionDep
from app.modules.anomalies import use_cases
from app.modules.anomalies.schemas import AnomalyRead

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("", operation_id="listAnomalies")
async def list_anomalies(
    session: SessionDep,
    vehicle_id: uuid.UUID | None = None,
    start_ts: int | None = None,
    end_ts: int | None = None,
    limit: int = 10,
) -> list[AnomalyRead]:
    anomalies = await use_cases.list_anomalies(session, vehicle_id, start_ts, end_ts, limit)
    return list(anomalies)
