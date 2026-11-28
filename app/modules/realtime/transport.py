from httpx import AsyncClient
from pydantic import BaseModel


class RealtimeTransport:
    def __init__(self, client: AsyncClient) -> None:
        self.client = client

    async def publish(self, channel: str, event: BaseModel) -> None:
        response = await self.client.post(
            "publish", json={"channel": channel, "data": event.model_dump(mode="json")}
        )
        response.raise_for_status()
