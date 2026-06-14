"""State derivation from a telemetry reading.

Called by the arq worker (one job per ingested reading, carrying the reading data so
no DB read-back is needed), or directly in tests. Compares the reading against
``vehicle_latest_state`` (the previous snapshot) and emits anomalies, zone entry
counts, and mission/maintenance transitions, then advances the latest-state row.
Everything runs in the caller's transaction.

Reading timestamps are epoch milliseconds; derived business records (anomalies,
missions, maintenance) are stamped with the equivalent UTC datetime.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.anomalies.models import Anomaly, AnomalyType
from app.modules.maintenance.models import Maintenance
from app.modules.missions.models import Mission, MissionStatus
from app.modules.telemetry.models import VehicleLatestState, VehicleStatus
from app.modules.zones.use_cases import get_or_create_zone, increment_entry_count
from app.settings import settings


@dataclass
class ReadingData:
    """A telemetry reading as passed to the worker (already resolved to a vehicle UUID)."""

    vehicle_id: uuid.UUID
    timestamp: int  # epoch milliseconds
    lat: float
    lon: float
    battery_pct: int
    speed_mps: float
    status: VehicleStatus
    error_codes: list[str] = field(default_factory=list)
    zone_entered: str | None = None


def _ms_to_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


async def process_reading(session: AsyncSession, reading: ReadingData) -> None:
    state = await session.get(VehicleLatestState, reading.vehicle_id)
    # Out-of-order / replay guard: never regress the latest state.
    # TODO (not for the POC): out of order events should be handled
    # in order to avoid missing anomalies or zone transitions
    if state is not None and reading.timestamp <= state.last_ts:
        return

    _detect_anomalies(session, reading, state)
    new_zone_id = await _handle_zone(session, reading, state)
    mission_id, maintenance_id = await _handle_status(session, reading, state)
    await _upsert_state(session, reading, state, new_zone_id, mission_id, maintenance_id)


def _detect_anomalies(
    session: AsyncSession, reading: ReadingData, state: VehicleLatestState | None
) -> None:
    ts = _ms_to_dt(reading.timestamp)

    def add(type_: AnomalyType, detail: dict) -> None:
        session.add(
            Anomaly(vehicle_id=reading.vehicle_id, type=type_, timestamp=ts, detail=detail)
        )

    if reading.speed_mps > settings.max_speed_mps:
        add(
            AnomalyType.overspeed,
            {"speed_mps": reading.speed_mps, "threshold": settings.max_speed_mps},
        )

    if reading.battery_pct < settings.min_battery_pct:
        add(
            AnomalyType.low_battery,
            {"battery_pct": reading.battery_pct, "threshold": settings.min_battery_pct},
        )

    for code in reading.error_codes or []:
        add(AnomalyType.error_code, {"code": code})

    if state is not None:
        dt = (reading.timestamp - state.last_ts) / 1000  # ms -> seconds
        if dt > 0:
            rate = (state.battery_pct - reading.battery_pct) / dt
            if rate > settings.max_battery_drop_pct_per_s:
                add(
                    AnomalyType.battery_drop,
                    {"rate_pct_per_s": rate, "threshold": settings.max_battery_drop_pct_per_s},
                )


async def _handle_zone(
    session: AsyncSession, reading: ReadingData, state: VehicleLatestState | None
) -> uuid.UUID | None:
    current_zone_id = state.current_zone_id if state else None
    if reading.zone_entered is None:
        return current_zone_id  # null = no zone change

    zone = await get_or_create_zone(session, reading.zone_entered)
    if zone.id == current_zone_id:
        return current_zone_id

    # Genuine entry into a new zone: bump the historical counter atomically.
    await increment_entry_count(session, zone.id)
    return zone.id


async def _handle_status(
    session: AsyncSession, reading: ReadingData, state: VehicleLatestState | None
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    prev_status = state.status if state else None
    active_mission_id = state.active_mission_id if state else None
    active_maintenance_id = state.active_maintenance_id if state else None
    new_status = reading.status
    ts = _ms_to_dt(reading.timestamp)

    # Recovered from a fault -> close the open maintenance record.
    if prev_status == VehicleStatus.faulted and new_status != VehicleStatus.faulted:
        if active_maintenance_id is not None:
            maint = await session.get(Maintenance, active_maintenance_id)
            if maint is not None:
                maint.active = False
                maint.closed_at = ts
        active_maintenance_id = None

    if new_status == VehicleStatus.faulted and prev_status != VehicleStatus.faulted:
        # Fault: cancel the active mission and open maintenance, atomically.
        if active_mission_id is not None:
            mission = await session.get(Mission, active_mission_id)
            if mission is not None:
                mission.status = MissionStatus.cancelled
                mission.ended_at = ts
            active_mission_id = None
        maint = Maintenance(vehicle_id=reading.vehicle_id, active=True, opened_at=ts)
        session.add(maint)
        await session.flush()
        active_maintenance_id = maint.id
    elif new_status == VehicleStatus.moving and prev_status != VehicleStatus.moving:
        mission = Mission(vehicle_id=reading.vehicle_id, status=MissionStatus.active, started_at=ts)
        session.add(mission)
        await session.flush()
        active_mission_id = mission.id
    elif new_status in (VehicleStatus.idle, VehicleStatus.charging) and prev_status not in (
        VehicleStatus.idle,
        VehicleStatus.charging,
    ):
        # Stopped -> finish the active mission.
        if active_mission_id is not None:
            mission = await session.get(Mission, active_mission_id)
            if mission is not None:
                mission.status = MissionStatus.completed
                mission.ended_at = ts
            active_mission_id = None

    return active_mission_id, active_maintenance_id


async def _upsert_state(
    session: AsyncSession,
    reading: ReadingData,
    state: VehicleLatestState | None,
    zone_id: uuid.UUID | None,
    mission_id: uuid.UUID | None,
    maintenance_id: uuid.UUID | None,
) -> None:
    if state is None:
        state = VehicleLatestState(vehicle_id=reading.vehicle_id)
        session.add(state)
    state.last_ts = reading.timestamp
    state.lat = reading.lat
    state.lon = reading.lon
    state.battery_pct = reading.battery_pct
    state.speed_mps = reading.speed_mps
    state.status = reading.status
    state.current_zone_id = zone_id
    state.active_mission_id = mission_id
    state.active_maintenance_id = maintenance_id
    await session.flush()
