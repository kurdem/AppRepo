"""Authentifizierung: ermittelt den Aufrufer (Benutzer-Session oder API-Token)."""

from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import API_TOKEN_PREFIX, constant_time_equals, csrf_for_session, sha256
from app.models import ApiToken, Session, User
from app.models.base import utcnow

SESSION_COOKIE = "apprepo_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class Principal:
    user: User | None = None
    api_token: ApiToken | None = None
    session: Session | None = None

    @property
    def is_platform_admin(self) -> bool:
        return bool(self.user and self.user.is_platform_admin)

    @property
    def user_id(self):
        return self.user.id if self.user else None

    @property
    def api_token_id(self):
        return self.api_token.id if self.api_token else None


def client_ip(request: Request) -> str | None:
    hops = get_settings().trusted_proxy_count
    forwarded = request.headers.get("x-forwarded-for")
    if hops > 0 and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-min(hops, len(parts))]
    return request.client.host if request.client else None


def _unauthorized(detail: str = "Nicht angemeldet") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail)


def _from_api_token(raw: str, db: DbSession) -> Principal:
    if not raw.startswith(API_TOKEN_PREFIX):
        raise _unauthorized("Ungültiges API-Token")
    token = db.scalar(select(ApiToken).where(ApiToken.token_hash == sha256(raw)))
    now = utcnow()
    if (
        token is None
        or token.revoked_at is not None
        or (token.expires_at is not None and token.expires_at <= now)
        or token.tenant.status != "active"
    ):
        raise _unauthorized("Ungültiges oder abgelaufenes API-Token")
    if token.last_used_at is None or now - token.last_used_at > timedelta(minutes=1):
        token.last_used_at = now
        db.commit()
    return Principal(api_token=token)


def _from_session(raw: str, request: Request, db: DbSession) -> Principal:
    settings = get_settings()
    sess = db.scalar(select(Session).where(Session.token_hash == sha256(raw)))
    now = utcnow()
    if sess is None:
        raise _unauthorized()
    if sess.expires_at <= now or now - sess.last_seen_at > timedelta(minutes=settings.session_idle_minutes):
        db.delete(sess)
        db.commit()
        raise _unauthorized("Sitzung abgelaufen")
    if not sess.user.is_active:
        raise _unauthorized()
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not constant_time_equals(sent, csrf_for_session(raw)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="CSRF-Token fehlt oder ist ungültig")
    if now - sess.last_seen_at > timedelta(seconds=60):
        sess.last_seen_at = now
        db.commit()
    return Principal(user=sess.user, session=sess)


def get_principal(request: Request, db: DbSession = Depends(get_db)) -> Principal:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return _from_api_token(auth[7:].strip(), db)
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        return _from_session(raw, request, db)
    raise _unauthorized()


def require_password_ok(principal: Principal) -> None:
    if principal.user and principal.user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Passwortänderung erforderlich")


def get_user_principal(principal: Principal = Depends(get_principal)) -> Principal:
    """Nur interaktive Benutzer (keine API-Tokens)."""
    if principal.user is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Nur für angemeldete Benutzer")
    return principal


def require_platform_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.is_platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Nur für Platform Administratoren")
    require_password_ok(principal)
    return principal
