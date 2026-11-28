from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from httpx import AsyncClient

from app.core.config import RealtimeSettings
from app.modules.realtime.transport import RealtimeTransport


class ModuleProvider(Provider):
    @provide(scope=Scope.APP)
    async def transport(
        self, settings: RealtimeSettings
    ) -> AsyncIterator[RealtimeTransport]:
        async with AsyncClient(
            base_url=settings.api_url,
            headers={
                "X-API-Key": settings.api_key.get_secret_value(),
                "X-Centrifugo-Error-Mode": "transport",
            },
        ) as client:
            yield RealtimeTransport(client)
