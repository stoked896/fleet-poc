import uuid
from enum import StrEnum

from sqlalchemy import JSON, BigInteger, Float, ForeignKey, Integer, String
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class VehicleStatus(StrEnum):
    moving = "moving"
    idle = "idle"
    charging = "charging"
    faulted = "faulted"


class Telemetry(Base):
    """Raw per-vehicle reading. Becomes a TimescaleDB hypertable in the migration,
    partitioned by ``timestamp`` (time) and ``vehicle_id`` (hash space dimension).

    Composite PK ``(vehicle_id, timestamp)`` keeps the partition key in the only
    unique index, which Timescale requires.
    """

    __tablename__ = "telemetry"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    # Epoch milliseconds (the device-reported reading time).
    timestamp: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    battery_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    speed_mps: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[VehicleStatus] = mapped_column(
        SqlEnum(VehicleStatus, name="vehicle_status"), nullable=False
    )
    error_codes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    zone_entered: Mapped[str | None] = mapped_column(String(255), nullable=True)


class VehicleLatestState(Base):
    """One row per vehicle, upserted on every reading. Serves the optimized
    live-status query and holds the "previous" snapshot the worker diffs against.
    """

    __tablename__ = "vehicle_latest_state"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    # Epoch milliseconds of the last processed reading (cursor + live timestamp).
    last_ts: Mapped[int] = mapped_column(BigInteger, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    battery_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    speed_mps: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[VehicleStatus] = mapped_column(
        SqlEnum(VehicleStatus, name="vehicle_status"), nullable=False
    )
    current_zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id"), nullable=True)
    active_mission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("missions.id"), nullable=True
    )
    active_maintenance_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maintenance.id"), nullable=True
    )
