from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.anomalies.use_cases import list_anomalies
from app.modules.telemetry.models import VehicleStatus
from app.modules.telemetry.processing import ReadingData, process_reading
from app.modules.vehicles.models import Vehicle

T0 = 1_750_000_000_000  # epoch ms
SECOND = 1000


async def _vehicle(session: AsyncSession, external_id: str) -> Vehicle:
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


async def test_list_recent_default_limit_and_order(session: AsyncSession) -> None:
    v = await _vehicle(session, "v-1")
    # 12 overspeed anomalies at increasing timestamps.
    for i in range(12):
        await _emit(
            session, v.id, T0 + i * SECOND, speed_mps=20.0, status=VehicleStatus.moving
        )

    anomalies = await list_anomalies(session)
    assert len(anomalies) == 10  # default limit
    ts = [a.timestamp for a in anomalies]
    assert ts == sorted(ts, reverse=True)  # newest first
    assert ts[0] == T0 + 11 * SECOND
    assert anomalies[0].external_id == "v-1"


async def test_filter_by_vehicle(session: AsyncSession) -> None:
    v1 = await _vehicle(session, "v-1")
    v2 = await _vehicle(session, "v-2")
    await _emit(session, v1.id, T0, speed_mps=20.0, status=VehicleStatus.moving)
    await _emit(session, v2.id, T0, speed_mps=20.0, status=VehicleStatus.moving)

    only_v1 = await list_anomalies(session, vehicle_id=v1.id)
    assert {a.vehicle_id for a in only_v1} == {v1.id}


async def test_filter_by_time_range_and_limit(session: AsyncSession) -> None:
    v = await _vehicle(session, "v-1")
    for i in range(5):
        await _emit(
            session, v.id, T0 + i * SECOND, speed_mps=20.0, status=VehicleStatus.moving
        )

    # Range covering only i=1,2,3.
    ranged = await list_anomalies(session, start_ts=T0 + SECOND, end_ts=T0 + 3 * SECOND)
    assert {a.timestamp for a in ranged} == {T0 + SECOND, T0 + 2 * SECOND, T0 + 3 * SECOND}

    limited = await list_anomalies(session, limit=2)
    assert len(limited) == 2
