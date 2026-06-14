"""arq worker: derives state from telemetry readings out of the request path.

Run with: ``arq app.worker.WorkerSettings`` (see Makefile ``worker-dev``).
"""

import uuid
from typing import Any

import app.models  # noqa: F401 - register all ORM models for FK resolution
from app.database.session import async_session_factory
from app.modules.telemetry.models import VehicleStatus
from app.modules.telemetry.processing import ReadingData, process_reading
from app.queue import redis_settings


async def process_reading_job(ctx: dict[str, Any], payload: dict[str, Any]) -> None:
    reading = ReadingData(
        vehicle_id=uuid.UUID(payload["vehicle_id"]),
        timestamp=payload["timestamp"],
        lat=payload["lat"],
        lon=payload["lon"],
        battery_pct=payload["battery_pct"],
        speed_mps=payload["speed_mps"],
        status=VehicleStatus(payload["status"]),
        error_codes=payload["error_codes"],
        zone_entered=payload["zone_entered"],
    )
    async with async_session_factory() as session:
        try:
            await process_reading(session, reading)
            await session.commit()
        except Exception:
            await session.rollback()
            raise


class WorkerSettings:
    functions = [process_reading_job]
    redis_settings = redis_settings()
