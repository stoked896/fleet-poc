from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.telemetry.models import VehicleStatus
from app.modules.telemetry.processing import ReadingData, process_reading
from app.modules.telemetry.use_cases import get_fleet_status
from app.modules.vehicles.models import Vehicle

T0 = 1_750_000_000_000


async def _vehicle(session: AsyncSession, external_id: str) -> Vehicle:
    vehicle = Vehicle(external_id=external_id)
    session.add(vehicle)
    await session.flush()
    return vehicle


async def _set_status(session: AsyncSession, external_id: str, status: VehicleStatus) -> None:
    v = await _vehicle(session, external_id)
    await process_reading(
        session,
        ReadingData(
            vehicle_id=v.id,
            timestamp=T0,
            lat=0.0,
            lon=0.0,
            battery_pct=100,
            speed_mps=0.0,
            status=status,
            error_codes=[],
            zone_entered=None,
        ),
    )


async def test_fleet_status_counts_and_zero_fill(session: AsyncSession) -> None:
    # Empty fleet -> all zero.
    empty = await get_fleet_status(session)
    assert empty.model_dump() == {"moving": 0, "idle": 0, "charging": 0, "faulted": 0, "total": 0}

    await _set_status(session, "v-1", VehicleStatus.moving)
    await _set_status(session, "v-2", VehicleStatus.moving)
    await _set_status(session, "v-3", VehicleStatus.faulted)

    status = await get_fleet_status(session)
    assert status.moving == 2
    assert status.faulted == 1
    assert status.idle == 0
    assert status.charging == 0
    assert status.total == 3
