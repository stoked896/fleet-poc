from fastapi import APIRouter

from app.deps import SessionDep
from app.modules.zones import use_cases
from app.modules.zones.schemas import ZoneRead

router = APIRouter(prefix="/zones", tags=["zones"])


@router.get("", operation_id="listZones")
async def list_zones(session: SessionDep) -> list[ZoneRead]:
    zones = await use_cases.list_zones(session)
    return [ZoneRead.model_validate(z) for z in zones]
