import uuid
from enum import StrEnum

from pydantic import BaseModel, Field

from app.modules.telemetry.models import VehicleStatus


class TelemetryCreate(BaseModel):
    """A single reading as emitted by a device. ``vehicle_id`` is the device-facing
    external id (e.g. "v-12"); ``timestamp`` is epoch milliseconds."""

    vehicle_id: str
    timestamp: int
    lat: float
    lon: float
    battery_pct: int
    speed_mps: float
    status: VehicleStatus
    error_codes: list[str] = Field(default_factory=list)
    zone_entered: str | None = None


class IngestAck(BaseModel):
    """Returned on accept. Exposes the resolved internal vehicle UUID."""

    vehicle_id: uuid.UUID
    timestamp: int


class LatestStateSort(StrEnum):
    last_ts = "last_ts"
    external_id = "external_id"


class FleetStatusRead(BaseModel):
    """Current vehicle counts per status, plus total. All statuses always present."""

    moving: int = 0
    idle: int = 0
    charging: int = 0
    faulted: int = 0
    total: int = 0


class LatestStateRead(BaseModel):
    vehicle_id: uuid.UUID
    external_id: str | None
    last_ts: int
    lat: float
    lon: float
    battery_pct: int
    speed_mps: float
    status: VehicleStatus
    current_zone_id: uuid.UUID | None
    active_mission_id: uuid.UUID | None
    active_maintenance_id: uuid.UUID | None
