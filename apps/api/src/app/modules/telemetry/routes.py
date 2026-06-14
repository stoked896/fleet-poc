from fastapi import APIRouter, status

from app.deps import SessionDep
from app.modules.telemetry import use_cases
from app.modules.telemetry.schemas import (
    FleetStatusRead,
    IngestAck,
    LatestStateRead,
    LatestStateSort,
    TelemetryCreate,
)
from app.queue import ArqDep

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, operation_id="ingestTelemetry")
async def ingest_telemetry(data: TelemetryCreate, session: SessionDep, arq: ArqDep) -> IngestAck:
    reading = await use_cases.ingest(session, data)
    if arq is not None:
        # Pass the whole reading so the worker needn't re-query telemetry.
        await arq.enqueue_job(
            "process_reading_job",
            {
                "vehicle_id": str(reading.vehicle_id),
                "timestamp": reading.timestamp,
                "lat": reading.lat,
                "lon": reading.lon,
                "battery_pct": reading.battery_pct,
                "speed_mps": reading.speed_mps,
                "status": reading.status.value,
                "error_codes": reading.error_codes,
                "zone_entered": reading.zone_entered,
            },
        )
    return IngestAck(vehicle_id=reading.vehicle_id, timestamp=reading.timestamp)


@router.get("/latest", operation_id="listLatestStates")
async def list_latest_states(
    session: SessionDep, sort_by: LatestStateSort = LatestStateSort.last_ts
) -> list[LatestStateRead]:
    return list(await use_cases.list_latest_states(session, sort_by))


@router.get("/fleet-status", operation_id="getFleetStatus")
async def get_fleet_status(session: SessionDep) -> FleetStatusRead:
    return await use_cases.get_fleet_status(session)
