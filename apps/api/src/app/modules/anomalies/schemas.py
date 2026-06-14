import uuid

from pydantic import BaseModel

from app.modules.anomalies.models import AnomalyType


class AnomalyRead(BaseModel):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    external_id: str | None
    type: AnomalyType
    timestamp: int  # epoch milliseconds
    detail: dict | None
