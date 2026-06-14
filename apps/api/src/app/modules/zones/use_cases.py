import uuid
from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.modules.zones.models import Zone

# Zones known to the fleet, seeded into the DB at API startup if absent.
ZONE_NAMES: tuple[str, ...] = (
    "inbound_dock_a",
    "inbound_dock_b",
    "receiving_staging",
    "aisle_a",
    "aisle_b",
    "aisle_c",
    "high_bay_1",
    "high_bay_2",
    "bulk_storage",
    "pick_zone_1",
    "pick_zone_2",
    "pack_station",
    "sort_belt",
    "outbound_dock_a",
    "outbound_dock_b",
    "shipping_staging",
    "charging_bay_1",
    "charging_bay_2",
    "charging_bay_3",
    "maintenance_bay",
)


async def seed_zones(session: AsyncSession) -> None:
    """Create any zone from ZONE_NAMES that does not yet exist (idempotent)."""
    result = await session.execute(select(Zone.name))
    existing = set(result.scalars().all())
    for name in ZONE_NAMES:
        if name not in existing:
            session.add(Zone(name=name))
    await session.flush()


async def get_or_create_zone(session: AsyncSession, name: str) -> Zone:
    result = await session.execute(select(Zone).where(Zone.name == name))
    zone = result.scalar_one_or_none()
    if zone is None:
        zone = Zone(name=name)
        session.add(zone)
        await session.flush()
        await session.refresh(zone)
    return zone


async def list_zones(session: AsyncSession) -> Sequence[Zone]:
    result = await session.execute(select(Zone).order_by(Zone.name))
    return result.scalars().all()


async def increment_entry_count(session: AsyncSession, zone_id: uuid.UUID) -> None:
    """Atomically bump a zone's historical entry count.

    A row-level ``entry_count = entry_count + 1`` UPDATE so concurrent entries from
    multiple vehicles at the same instant each count exactly once.
    """
    await session.execute(
        update(Zone).where(Zone.id == zone_id).values(entry_count=Zone.entry_count + 1)
    )


async def get_zone(session: AsyncSession, zone_id: uuid.UUID) -> Zone:
    zone = await session.get(Zone, zone_id)
    if zone is None:
        raise NotFoundError("Zone not found")
    return zone
