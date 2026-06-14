import uuid

from fastapi import APIRouter, status

from app.deps import SessionDep
from app.modules.vehicles import use_cases
from app.modules.vehicles.schemas import VehicleCreate, VehicleRead, VehicleUpdate

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.get("", operation_id="listVehicles")
async def list_vehicles(session: SessionDep) -> list[VehicleRead]:
    vehicles = await use_cases.list_vehicles(session)
    return [VehicleRead.model_validate(v) for v in vehicles]


@router.get("/{vehicle_id}", operation_id="getVehicle")
async def get_vehicle(vehicle_id: uuid.UUID, session: SessionDep) -> VehicleRead:
    vehicle = await use_cases.get_vehicle(session, vehicle_id)
    return VehicleRead.model_validate(vehicle)


@router.post("", status_code=status.HTTP_201_CREATED, operation_id="createVehicle")
async def create_vehicle(data: VehicleCreate, session: SessionDep) -> VehicleRead:
    vehicle = await use_cases.create_vehicle(session, data)
    return VehicleRead.model_validate(vehicle)


@router.patch("/{vehicle_id}", operation_id="updateVehicle")
async def update_vehicle(
    vehicle_id: uuid.UUID, data: VehicleUpdate, session: SessionDep
) -> VehicleRead:
    vehicle = await use_cases.update_vehicle(session, vehicle_id, data)
    return VehicleRead.model_validate(vehicle)


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteVehicle",
)
async def delete_vehicle(vehicle_id: uuid.UUID, session: SessionDep) -> None:
    await use_cases.delete_vehicle(session, vehicle_id)
