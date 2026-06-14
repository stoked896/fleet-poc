from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.telemetry.models import Telemetry, VehicleLatestState
from app.modules.telemetry.schemas import (
    FleetStatusRead,
    LatestStateRead,
    LatestStateSort,
    TelemetryCreate,
)
from app.modules.vehicles import use_cases as vehicles
from app.modules.vehicles.models import Vehicle


async def ingest(session: AsyncSession, data: TelemetryCreate) -> Telemetry:
    """Persist a raw reading, auto-registering the device by external id.

    Derivation (anomalies, zones, missions) happens later in the worker — this
    write is the durable source of truth.
    """
    vehicle = await vehicles.get_or_create_by_external_id(session, data.vehicle_id)
    reading = Telemetry(
        vehicle_id=vehicle.id,
        timestamp=data.timestamp,
        lat=data.lat,
        lon=data.lon,
        battery_pct=data.battery_pct,
        speed_mps=data.speed_mps,
        status=data.status,
        error_codes=data.error_codes,
        zone_entered=data.zone_entered,
    )
    session.add(reading)
    await session.flush()
    return reading


async def list_latest_states(
    session: AsyncSession, sort_by: LatestStateSort = LatestStateSort.last_ts
) -> Sequence[LatestStateRead]:
    """Live status for every vehicle — one indexed row each, no history scan.

    Joins ``vehicles`` to expose/sort by ``external_id``.
    """
    order = (
        Vehicle.external_id.asc()
        if sort_by == LatestStateSort.external_id
        else VehicleLatestState.last_ts.desc()
    )
    result = await session.execute(
        select(VehicleLatestState, Vehicle.external_id)
        .join(Vehicle, Vehicle.id == VehicleLatestState.vehicle_id)
        .order_by(order)
    )
    return [
        LatestStateRead(
            vehicle_id=state.vehicle_id,
            external_id=external_id,
            last_ts=state.last_ts,
            lat=state.lat,
            lon=state.lon,
            battery_pct=state.battery_pct,
            speed_mps=state.speed_mps,
            status=state.status,
            current_zone_id=state.current_zone_id,
            active_mission_id=state.active_mission_id,
            active_maintenance_id=state.active_maintenance_id,
        )
        for state, external_id in result.all()
    ]


async def get_fleet_status(session: AsyncSession) -> FleetStatusRead:
    """Current vehicle counts per status, from vehicle_latest_state."""
    result = await session.execute(
        select(VehicleLatestState.status, func.count()).group_by(VehicleLatestState.status)
    )
    counts = {status.value: count for status, count in result.all()}
    return FleetStatusRead(**counts, total=sum(counts.values()))
