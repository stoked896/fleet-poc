import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Uuid
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class MissionStatus(StrEnum):
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class Mission(Base):
    """A run that starts when a vehicle begins moving and ends when it stops/faults.

    At most one ``active`` mission per vehicle (enforced by a partial unique index
    added in the migration).
    """

    __tablename__ = "missions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    status: Mapped[MissionStatus] = mapped_column(
        SqlEnum(MissionStatus, name="mission_status"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
