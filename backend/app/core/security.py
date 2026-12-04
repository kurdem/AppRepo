"""Kryptografische Hilfsfunktionen: Passwort-Hashing, Tokens, CSRF."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id mit Bibliotheks-Defaults (RFC 9106 low-memory)

# Wird bei unbekanntem Benutzer verglichen, damit die Antwortzeit gleich bleibt.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")

API_TOKEN_PREFIX = "ar_"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def csrf_for_session(session_token: str) -> str:
    """CSRF-Token wird deterministisch aus dem Session-Token abgeleitet (HMAC).

    Dadurch ist es an genau eine Session gebunden und muss nicht separat gespeichert werden.
    """
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"csrf:{session_token}".encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_api_token() -> tuple[str, str]:
    """Liefert (Klartext-Token, Präfix). Der Präfix dient der Anzeige/Identifikation."""
    prefix = secrets.token_hex(4)
    return f"{API_TOKEN_PREFIX}{prefix}_{secrets.token_urlsafe(32)}", prefix
