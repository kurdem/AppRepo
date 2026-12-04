"""Zentrale Konfiguration. Alle Werte kommen aus Umgebungsvariablen (Präfix APPREPO_)."""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APPREPO_", env_file=None, extra="ignore")

    environment: str = Field("production", description="production | development | test")
    database_url: str = "postgresql+psycopg://apprepo:apprepo@localhost:5432/apprepo"

    # Wird für die Bindung des CSRF-Tokens an die Session verwendet (HMAC).
    # Ist kein Wert gesetzt, wird er einmalig zufällig erzeugt und in secret_key_file abgelegt.
    secret_key: str = INSECURE_DEFAULT_SECRET
    secret_key_file: str | None = None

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
        if self.secret_key == INSECURE_DEFAULT_SECRET and self.secret_key_file:
            self.secret_key = _load_or_create_secret(self.secret_key_file)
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


def _load_or_create_secret(path: str) -> str:
    p = Path(path)
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return p.read_text().strip()
    secret = secrets.token_urlsafe(48)
    with os.fdopen(fd, "w") as f:
        f.write(secret)
    return secret


@lru_cache
def get_settings() -> Settings:
    return Settings()
