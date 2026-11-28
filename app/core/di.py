from dishka import BaseScope, Provider, Scope, provide

from app.core.config import (
    AppSettings,
    AuthSettings,
    CacheSettings,
    DatabaseSettings,
    RealtimeSettings,
    Settings,
)


class SettingsProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def settings(self) -> Settings:
        return Settings()

    @provide
    def app(self, settings: Settings) -> AppSettings:
        return settings.app

    @provide
    def database(self, settings: Settings) -> DatabaseSettings:
        return settings.database

    @provide
    def cache_settings(self, settings: Settings) -> CacheSettings:
        return settings.cache

    @provide
    def realtime(self, settings: Settings) -> RealtimeSettings:
        return settings.realtime

    @provide
    def auth(self, settings: Settings) -> AuthSettings:
        return settings.auth
