"""Zentrale Konfiguration. Alle Werte kommen aus Umgebungsvariablen (Präfix APPREPO_)."""

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APPREPO_", env_file=None, extra="ignore")

    environment: str = Field("production", description="production | development | test")
    database_url: str = "postgresql+psycopg://apprepo:apprepo@localhost:5432/apprepo"

    # Wird für die Bindung des CSRF-Tokens an die Session verwendet (HMAC).
    secret_key: str = INSECURE_DEFAULT_SECRET

    session_ttl_hours: int = 12
    session_idle_minutes: int = 120
    cookie_secure: bool = True

    login_max_failures: int = 5
    login_lock_minutes: int = 15
    login_rate_per_minute: int = 10

    password_min_length: int = 12

    # Initialer Platform Administrator (nur wenn noch kein Benutzer existiert).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    # Anzahl vertrauenswürdiger Proxies vor dem Backend (für X-Forwarded-For).
    trusted_proxy_count: int = 1

    @model_validator(mode="after")
    def _check_secret(self) -> "Settings":
        if self.environment == "production" and (
            self.secret_key == INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32
        ):
            raise ValueError(
                "APPREPO_SECRET_KEY muss in Produktion gesetzt sein (mind. 32 Zeichen)."
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
