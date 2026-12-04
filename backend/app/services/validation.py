"""Wiederverwendbare Feldvalidierungen (URLs ohne Zugangsdaten, Pfade, Hashes)."""

import re
from typing import Annotated
from urllib.parse import parse_qsl, urlsplit

from pydantic import AfterValidator, BeforeValidator, Field

# Query-Parameter, die typischerweise Zugangsdaten tragen (inkl. Azure-SAS-Signatur "sig").
SECRET_QUERY_KEYS = {
    "password", "passwd", "pwd", "pass", "secret", "token", "access_token", "api_key",
    "apikey", "key", "sig", "signature", "auth", "credential", "credentials", "client_secret",
}

_UNC_RE = re.compile(r"^\\\\[^\\/:*?\"<>|\s]+\\[^\\]+")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def empty_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def strip_str(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def assert_no_credentials(url: str) -> str:
    parts = urlsplit(url)
    if parts.username or parts.password or "@" in parts.netloc:
        raise ValueError("URLs dürfen keine Zugangsdaten (benutzer:passwort@) enthalten.")
    for key, _ in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in SECRET_QUERY_KEYS:
            raise ValueError(
                f"URL enthält den Parameter '{key}', der Zugangsdaten tragen kann. "
                "Bitte ohne Token/Signatur speichern und Zugriff in den Zugriffshinweisen beschreiben."
            )
    return url


def validate_web_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("Ungültige URL – erwartet http:// oder https://")
    return assert_no_credentials(value)


def validate_location(value: str) -> str:
    """URL oder UNC-Pfad (\\\\server\\share)."""
    if value.startswith("\\\\"):
        if not _UNC_RE.match(value):
            raise ValueError("Ungültiger UNC-Pfad – erwartet \\\\server\\freigabe\\…")
        return value
    parts = urlsplit(value)
    if parts.scheme in ("http", "https", "smb") and parts.netloc:
        return assert_no_credentials(value)
    raise ValueError("Erwartet URL (https://…) oder UNC-Pfad (\\\\server\\freigabe)")


def validate_sha256(value: str) -> str:
    if not _SHA256_RE.match(value):
        raise ValueError("SHA256 muss aus 64 Hexadezimalzeichen bestehen.")
    return value.lower()


OptStr = Annotated[str | None, BeforeValidator(empty_to_none)]
WebUrl = Annotated[str, BeforeValidator(strip_str), Field(max_length=1000), AfterValidator(validate_web_url)]
OptWebUrl = Annotated[
    str | None, BeforeValidator(empty_to_none), Field(max_length=1000),
    AfterValidator(lambda v: validate_web_url(v) if v else v),
]
OptLocation = Annotated[
    str | None, BeforeValidator(empty_to_none), Field(max_length=1000),
    AfterValidator(lambda v: validate_location(v) if v else v),
]
OptSha256 = Annotated[
    str | None, BeforeValidator(empty_to_none), AfterValidator(lambda v: validate_sha256(v) if v else v)
]


def like_pattern(term: str) -> str:
    """Escaped ein Suchwort für ILIKE (keine Wildcard-Injection)."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
