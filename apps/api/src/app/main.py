import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database.session import async_session_factory
from app.errors import AppError
from app.modules.health.routes import router as health_router
from app.modules.zones.use_cases import seed_zones
from app.queue import create_arq_pool
from app.router import api_router
from app.settings import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    async with async_session_factory() as session:
        await seed_zones(session)
        await session.commit()
    try:
        app.state.arq_redis = await create_arq_pool()
    except Exception:  # noqa: BLE001 - Redis is optional for running the API alone
        logger.warning("Could not connect to Redis; telemetry processing disabled")
        app.state.arq_redis = None
    yield
    pool = getattr(app.state, "arq_redis", None)
    if pool is not None:
        close = getattr(pool, "aclose", None) or pool.close
        await close()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.api_title, version=settings.api_version, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()
