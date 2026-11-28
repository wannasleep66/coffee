from collections.abc import AsyncIterator

from dishka import BaseScope, Provider, Scope, provide
from redis.asyncio import Redis

from app.core.config import CacheSettings


class CacheProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    async def client(self, settings: CacheSettings) -> AsyncIterator[Redis]:
        async with Redis.from_url(settings.url) as client:
            yield client
