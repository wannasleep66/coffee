from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from dishka import BaseScope, Provider, Scope, provide
from pydantic import SecretStr

from app.core.config import AuthSettings, RealtimeSettings

MISSING_SUBJECT = "Session subject is required"
INVALID_SUBJECT = "Invalid session subject"


@dataclass(frozen=True)
class Session:
    subject: str


def _encode(subject: str, key: SecretStr, ttl: timedelta) -> str:
    if not subject:
        raise ValueError(MISSING_SUBJECT)
    return jwt.encode(
        {"sub": subject, "exp": datetime.now(UTC) + ttl},
        key.get_secret_value(),
        algorithm="HS256",
    )


class Encryptor:
    def __init__(self, auth: AuthSettings, realtime: RealtimeSettings) -> None:
        self.auth = auth
        self.realtime = realtime

    def session_token(self, session: Session, ttl: timedelta) -> str:
        return _encode(session.subject, self.auth.secret, ttl)

    def verify_session(self, token: str) -> Session:
        claims = jwt.decode(
            token,
            self.auth.secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
        if not isinstance(claims["sub"], str) or not claims["sub"]:
            raise jwt.InvalidTokenError(INVALID_SUBJECT)
        return Session(subject=claims["sub"])

    def connection_token(self, session: Session) -> str:
        return _encode(
            session.subject, self.realtime.token_secret, timedelta(minutes=30)
        )


class SecurityProvider(Provider):
    scope: BaseScope | None = Scope.APP
    encryptor = provide(Encryptor)
