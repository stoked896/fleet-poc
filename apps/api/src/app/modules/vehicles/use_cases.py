import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.modules.vehicles.models import Vehicle
from app.modules.vehicles.schemas import VehicleCreate, VehicleUpdate


async def list_vehicles(session: AsyncSession) -> Sequence[Vehicle]:
    result = await session.execute(select(Vehicle).order_by(Vehicle.created_at.desc()))
    return result.scalars().all()


async def get_vehicle(session: AsyncSession, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = await session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    return vehicle


async def create_vehicle(session: AsyncSession, data: VehicleCreate) -> Vehicle:
    vehicle = Vehicle(external_id=data.external_id)
    session.add(vehicle)
    await session.flush()
    await session.refresh(vehicle)
    return vehicle


async def get_or_create_by_external_id(session: AsyncSession, external_id: str) -> Vehicle:
    """Resolve a vehicle by its device-facing external id, creating it on first sight.

    Telemetry arrives keyed by a human id (e.g. "v-12"); an unknown device is
    auto-registered so ingestion never drops readings.
    """
    result = await session.execute(select(Vehicle).where(Vehicle.external_id == external_id))
    vehicle = result.scalar_one_or_none()
    if vehicle is None:
        vehicle = Vehicle(external_id=external_id)
        session.add(vehicle)
        await session.flush()
        await session.refresh(vehicle)
    return vehicle


async def update_vehicle(
    session: AsyncSession, vehicle_id: uuid.UUID, data: VehicleUpdate
) -> Vehicle:
    vehicle = await get_vehicle(session, vehicle_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(vehicle, field, value)
    await session.flush()
    await session.refresh(vehicle)
    return vehicle


async def delete_vehicle(session: AsyncSession, vehicle_id: uuid.UUID) -> None:
    vehicle = await get_vehicle(session, vehicle_id)
    await session.delete(vehicle)
    await session.flush()
