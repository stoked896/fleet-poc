from fastapi import APIRouter

from app.modules.vehicles.routes import router as vehicles_router

api_router = APIRouter()
api_router.include_router(vehicles_router)
