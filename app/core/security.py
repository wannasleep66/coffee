from typing import Annotated

import jwt
from dishka.integrations.fastapi import FromDishka, inject
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from app.core.encryptor import Encryptor, Session

SESSION_COOKIE = "coffee_session"
BearerToken = Annotated[
    HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
]
CookieToken = Annotated[
    str | None, Depends(APIKeyCookie(name=SESSION_COOKIE, auto_error=False))
]


@inject
async def get_session(
    token: BearerToken, cookie: CookieToken, encryptor: FromDishka[Encryptor]
) -> Session:
    try:
        return encryptor.verify_session(token.credentials if token else cookie or "")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


SessionDep = Annotated[Session, Depends(get_session)]
