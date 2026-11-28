from pydantic import BaseModel


class SubscriptionResponseSchema(BaseModel):
    token: str
