import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VehicleBase(BaseModel):
    model: str


class VehicleCreate(VehicleBase):
    pass


class VehicleUpdate(BaseModel):
    model: str | None = None


class VehicleRead(VehicleBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
