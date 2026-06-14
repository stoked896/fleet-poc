from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.anomalies.models import Anomaly, AnomalyType
from app.modules.maintenance.models import Maintenance
from app.modules.missions.models import Mission, MissionStatus
from app.modules.telemetry.models import VehicleLatestState, VehicleStatus
from app.modules.telemetry.processing import ReadingData, process_reading
from app.modules.vehicles.models import Vehicle
from app.modules.zones.use_cases import list_zones

T0 = 1_750_000_000_000  # epoch milliseconds
SECOND = 1000


async def _vehicle(session: AsyncSession, external_id: str = "v-1") -> Vehicle:
    vehicle = Vehicle(external_id=external_id)
    session.add(vehicle)
    await session.flush()
    return vehicle


async def _emit(session: AsyncSession, vehicle_id, ts_ms: int, **kw: object) -> None:
    fields: dict = {
        "lat": 0.0,
        "lon": 0.0,
        "battery_pct": 100,
        "speed_mps": 0.0,
        "status": VehicleStatus.idle,
        "error_codes": [],
        "zone_entered": None,
    }
    fields.update(kw)
    await process_reading(session, ReadingData(vehicle_id=vehicle_id, timestamp=ts_ms, **fields))


async def _anomaly_types(session: AsyncSession, vehicle_id) -> list[AnomalyType]:
    result = await session.execute(select(Anomaly.type).where(Anomaly.vehicle_id == vehicle_id))
    return list(result.scalars().all())


async def test_overspeed(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, speed_mps=10.0, status=VehicleStatus.moving)
    assert AnomalyType.overspeed in await _anomaly_types(session, v.id)


async def test_low_battery(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, battery_pct=10)
    assert AnomalyType.low_battery in await _anomaly_types(session, v.id)


async def test_error_codes(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, error_codes=["E1", "E2"])
    types = await _anomaly_types(session, v.id)
    assert types.count(AnomalyType.error_code) == 2


async def test_battery_drop(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, battery_pct=100)
    await _emit(session, v.id, T0 + SECOND, battery_pct=90)
    assert AnomalyType.battery_drop in await _anomaly_types(session, v.id)


async def test_zone_entry_count(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, zone_entered="charging_bay_1")
    # Same zone repeated -> not a new entry, no extra count.
    await _emit(session, v.id, T0 + SECOND, zone_entered="charging_bay_1")
    await _emit(session, v.id, T0 + 2 * SECOND, zone_entered="aisle_a")

    counts = {z.name: z.entry_count for z in await list_zones(session)}
    assert counts["charging_bay_1"] == 1
    assert counts["aisle_a"] == 1


async def test_zone_entry_count_multiple_vehicles(session: AsyncSession) -> None:
    v1 = await _vehicle(session, "v-1")
    v2 = await _vehicle(session, "v-2")

    await _emit(session, v1.id, T0, zone_entered="pack_station")
    await _emit(session, v2.id, T0, zone_entered="pack_station")

    counts = {z.name: z.entry_count for z in await list_zones(session)}
    assert counts["pack_station"] == 2


async def test_mission_started_and_completed(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, status=VehicleStatus.idle)
    await _emit(session, v.id, T0 + SECOND, status=VehicleStatus.moving)

    result = await session.execute(select(Mission).where(Mission.vehicle_id == v.id))
    mission = result.scalar_one()
    assert mission.status == MissionStatus.active

    await _emit(session, v.id, T0 + 2 * SECOND, status=VehicleStatus.charging)
    await session.refresh(mission)
    assert mission.status == MissionStatus.completed

    state = await session.get(VehicleLatestState, v.id)
    assert state is not None
    assert state.active_mission_id is None


async def test_fault_cancels_mission_and_opens_maintenance(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0, status=VehicleStatus.moving)
    await _emit(session, v.id, T0 + SECOND, status=VehicleStatus.faulted)

    result = await session.execute(select(Mission).where(Mission.vehicle_id == v.id))
    mission = result.scalar_one()
    assert mission.status == MissionStatus.cancelled

    result = await session.execute(select(Maintenance).where(Maintenance.vehicle_id == v.id))
    maint = result.scalar_one()
    assert maint.active is True

    # Recovery clears the active maintenance record.
    await _emit(session, v.id, T0 + 2 * SECOND, status=VehicleStatus.idle)
    await session.refresh(maint)
    assert maint.active is False
    assert maint.closed_at is not None

    state = await session.get(VehicleLatestState, v.id)
    assert state is not None
    assert state.active_maintenance_id is None


async def test_stale_reading_skipped(session: AsyncSession) -> None:
    v = await _vehicle(session)
    await _emit(session, v.id, T0 + 10 * SECOND, battery_pct=50)

    # An older reading arrives late: derivation must not regress state.
    await _emit(session, v.id, T0, battery_pct=99, speed_mps=20.0)

    state = await session.get(VehicleLatestState, v.id)
    assert state is not None
    assert state.last_ts == T0 + 10 * SECOND
    assert state.battery_pct == 50
    count = await session.scalar(
        select(func.count()).select_from(Anomaly).where(Anomaly.vehicle_id == v.id)
    )
    assert count == 0