from typing import Annotated

import jwt
from dishka.integrations.fastapi import FromDishka, inject
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.encryptor import Encryptor, Session

BearerToken = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


@inject
async def get_session(token: BearerToken, encryptor: FromDishka[Encryptor]) -> Session:
    try:
        return encryptor.verify_session(token.credentials)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


SessionDep = Annotated[Session, Depends(get_session)]
