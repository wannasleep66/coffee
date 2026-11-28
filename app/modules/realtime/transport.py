from httpx import AsyncClient

from app.modules.realtime.events import RealtimeEvent


class RealtimeTransport:
    def __init__(self, client: AsyncClient) -> None:
        self.client = client

    async def publish(self, channel: str, event: RealtimeEvent) -> None:
        response = await self.client.post(
            "publish",
            json={
                "channel": channel,
                "data": event.model_dump(mode="json"),
                "idempotency_key": str(event.payload.revision),
            },
        )
        response.raise_for_status()
