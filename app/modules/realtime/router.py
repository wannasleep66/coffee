from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter, Response

from app.core.encryptor import Encryptor
from app.core.security import SessionDep
from app.modules.realtime.schemas import SubscriptionResponseSchema

router = APIRouter(prefix="/api/realtime")


@router.post("/subscription")
@inject
async def subscribe(
    response: Response, session: SessionDep, encryptor: FromDishka[Encryptor]
) -> SubscriptionResponseSchema:
    response.headers["Cache-Control"] = "no-store"
    return SubscriptionResponseSchema(token=encryptor.connection_token(session))
