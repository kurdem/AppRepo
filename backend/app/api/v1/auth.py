"""Login, Logout, eigenes Profil, Passwortänderung."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.auth.principal import SESSION_COOKIE, Principal, client_ip, get_user_principal
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import RateLimiter
from app.core.security import csrf_for_session, hash_password, needs_rehash, new_token, sha256, verify_password
from app.models import Session, User
from app.models.base import utcnow
from app.schemas.identity import LoginIn, MembershipOut, MeOut, PasswordChangeIn
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["Authentifizierung"])

login_limiter = RateLimiter(get_settings().login_rate_per_minute, 60)


def build_me(user: User, csrf: str | None = None) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_platform_admin=user.is_platform_admin,
        must_change_password=user.must_change_password,
        memberships=sorted(
            [
                MembershipOut(
                    tenant_id=m.tenant_id,
                    tenant_name=m.tenant.name,
                    customer_code=m.tenant.customer_code,
                    tenant_status=m.tenant.status,
                    role=m.role.code,
                )
                for m in user.memberships
                if m.tenant.status == "active" or user.is_platform_admin
            ],
            key=lambda m: m.tenant_name.lower(),
        ),
        csrf_token=csrf,
    )


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: DbSession = Depends(get_db)) -> MeOut:
    settings = get_settings()
    ip = client_ip(request)
    if not login_limiter.hit(f"ip:{ip}"):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="Zu viele Anmeldeversuche")

    user = db.scalar(select(User).where(User.email == body.email))
    now = utcnow()
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, detail="E-Mail oder Passwort ungültig")

    if user is not None and user.locked_until and user.locked_until > now:
        verify_password(body.password, None)  # gleiche Antwortzeit
        audit(db, "auth.login_locked", user_id=user.id, ip=ip)
        db.commit()
        raise HTTPException(status.HTTP_423_LOCKED, detail="Konto vorübergehend gesperrt")

    if user is None or not verify_password(body.password, user.password_hash if user else None):
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_login_count = 0
            audit(db, "auth.login_failed", user_id=user.id, ip=ip)
        else:
            audit(db, "auth.login_failed", ip=ip, details={"email": body.email})
        db.commit()
        raise invalid

    if not user.is_active:
        audit(db, "auth.login_inactive", user_id=user.id, ip=ip)
        db.commit()
        raise invalid

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now

    raw = new_token()
    db.add(
        Session(
            user_id=user.id,
            token_hash=sha256(raw),
            expires_at=now + timedelta(hours=settings.session_ttl_hours),
            last_seen_at=now,
            ip=ip,
            user_agent=(request.headers.get("user-agent") or "")[:500],
        )
    )
    # Abgelaufene Sessions des Benutzers aufräumen
    db.execute(delete(Session).where(Session.user_id == user.id, Session.expires_at < now))
    audit(db, "auth.login", user_id=user.id, ip=ip)
    db.commit()
    db.refresh(user)

    response.set_cookie(
        SESSION_COOKIE,
        raw,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )
    return build_me(user, csrf_for_session(raw))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DbSession = Depends(get_db),
           principal: Principal = Depends(get_user_principal)) -> None:
    if principal.session is not None:
        audit(db, "auth.logout", principal=principal, ip=client_ip(request))
        db.delete(principal.session)
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me", response_model=MeOut)
def me(request: Request, principal: Principal = Depends(get_user_principal)) -> MeOut:
    raw = request.cookies.get(SESSION_COOKIE)
    return build_me(principal.user, csrf_for_session(raw) if raw else None)


@router.post("/password", status_code=204)
def change_password(body: PasswordChangeIn, request: Request, db: DbSession = Depends(get_db),
                    principal: Principal = Depends(get_user_principal)) -> None:
    user = principal.user
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Aktuelles Passwort ist falsch")
    if body.current_password == body.new_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Neues Passwort muss sich unterscheiden")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    # Alle anderen Sessions des Benutzers beenden
    db.execute(delete(Session).where(Session.user_id == user.id, Session.id != principal.session.id))
    audit(db, "auth.password_changed", principal=principal, ip=client_ip(request))
    db.commit()
