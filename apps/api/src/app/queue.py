from typing import Annotated

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from fastapi import Depends, Request

from app.settings import settings


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url)


async def create_arq_pool() -> ArqRedis:
    return await create_pool(redis_settings())


def get_arq(request: Request) -> ArqRedis | None:
    """Return the arq pool set on app.state during lifespan, or None.

    None in test/standalone contexts where no Redis is wired — callers must skip
    enqueueing rather than fail.
    """
    return getattr(request.app.state, "arq_redis", None)


ArqDep = Annotated[ArqRedis | None, Depends(get_arq)]
