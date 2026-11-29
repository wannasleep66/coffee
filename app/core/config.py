from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="APP_"
    )

    name: str = "coffee"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="POSTGRES_"
    )

    host: str = "localhost"
    port: int = Field(default=55432, ge=1, le=65535)
    user: str = "coffee"
    password: SecretStr = SecretStr("coffee")
    db: str = "coffee"

    @property
    def dsn(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.db,
        )


class CacheSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="REDIS_"
    )

    url: str = "redis://localhost:56379/0"


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="AUTH_"
    )

    secret: SecretStr = Field(min_length=32)
    admin_password: SecretStr = SecretStr("")


class RealtimeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="CENTRIFUGO_"
    )

    api_url: str = "http://localhost:18001/api/"
    api_key: SecretStr
    token_secret: SecretStr = Field(min_length=32)


class Settings(BaseModel):
    auth: AuthSettings = Field(default_factory=AuthSettings)
    app: AppSettings = Field(default_factory=AppSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    realtime: RealtimeSettings = Field(default_factory=RealtimeSettings)
