from fastapi import APIRouter

# Register every ORM model on Base.metadata (some have no router of their own).
import app.models  # noqa: F401
from app.modules.anomalies.routes import router as anomalies_router
from app.modules.telemetry.routes import router as telemetry_router
from app.modules.vehicles.routes import router as vehicles_router
from app.modules.zones.routes import router as zones_router

api_router = APIRouter()
api_router.include_router(vehicles_router)
api_router.include_router(telemetry_router)
api_router.include_router(zones_router)
api_router.include_router(anomalies_router)
