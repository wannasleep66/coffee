from pydantic import BaseModel, SecretStr


class LoginSchema(BaseModel):
    username: str
    password: SecretStr
