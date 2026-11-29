from datetime import timedelta

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter, Request, Response

from app.core.encryptor import Encryptor
from app.core.security import SESSION_COOKIE, SessionDep
from app.modules.auth.schemas import LoginSchema
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/api/session")
SESSION_TTL = timedelta(hours=8)


@router.post("", status_code=204)
@inject
async def login(
    body: LoginSchema,
    request: Request,
    response: Response,
    service: FromDishka[AuthService],
    encryptor: FromDishka[Encryptor],
) -> None:
    session = await service.authenticate(
        body.username, body.password.get_secret_value()
    )
    response.set_cookie(
        SESSION_COOKIE,
        encryptor.session_token(session, SESSION_TTL),
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="strict",
        path="/api",
        secure=request.url.scheme == "https",
    )
    response.headers["Cache-Control"] = "no-store"


@router.get("", status_code=204)
async def check_session(_session: SessionDep, response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.delete("", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/api", httponly=True, samesite="strict"
    )
