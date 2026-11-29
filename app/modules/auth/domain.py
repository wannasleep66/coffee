from dataclasses import dataclass, field


@dataclass(frozen=True)
class UserCredentials:
    username: str
    password_hash: str = field(repr=False)
