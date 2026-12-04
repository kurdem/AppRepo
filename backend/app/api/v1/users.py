"""Benutzerverwaltung: mandantenbezogen (Tenant Admin) und global (Platform Admin)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.principal import Principal, client_ip, require_platform_admin
from app.core.db import get_db
from app.core.security import hash_password
from app.models import Role, Session, Tenant, TenantUser, User
from app.models.enums import RoleCode
from app.schemas.common import UserRef
from app.schemas.identity import (
    MembershipIn,
    MembershipOut,
    TenantMemberOut,
    UserAdminCreateIn,
    UserAdminUpdateIn,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)
from app.services.audit import audit
from app.tenancy.context import Perm, TenantContext, not_found, require

router = APIRouter(tags=["Benutzer"])


def role_by_code(db: DbSession, code: RoleCode) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:  # pragma: no cover - Stammdaten fehlen
        raise HTTPException(500, detail="Rollen-Stammdaten fehlen")
    return role


def _other_tenant_count(db: DbSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count()).select_from(TenantUser).where(
            TenantUser.user_id == user_id, TenantUser.tenant_id != tenant_id
        )
    ) or 0


def _assert_not_last_admin(db: DbSession, tenant_id: uuid.UUID, user_id: uuid.UUID) -> None:
    others = db.scalar(
        select(func.count()).select_from(TenantUser).join(Role).where(
            TenantUser.tenant_id == tenant_id,
            Role.code == RoleCode.tenant_admin,
            TenantUser.user_id != user_id,
        )
    )
    if not others:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail="Der letzte Tenant Administrator kann nicht entfernt werden")


def _kill_sessions(db: DbSession, user_id: uuid.UUID) -> None:
    db.execute(delete(Session).where(Session.user_id == user_id))


def _member_out(db: DbSession, m: TenantUser) -> TenantMemberOut:
    return TenantMemberOut(
        user_id=m.user_id,
        email=m.user.email,
        display_name=m.user.display_name,
        is_active=m.user.is_active,
        role=m.role.code,
        last_login_at=m.user.last_login_at,
        other_tenant_count=_other_tenant_count(db, m.user_id, m.tenant_id),
    )


# ======================================================================================
# Mandantenbezogen
# ======================================================================================


@router.get("/members", response_model=list[UserRef])
def list_members_short(ctx: TenantContext = Depends(require(Perm.READ))):
    """Benutzer des Mandanten (Auswahl Owner, Paketierer, Verantwortlicher)."""
    return ctx.db.scalars(
        select(User).join(TenantUser).where(TenantUser.tenant_id == ctx.tenant_id, User.is_active)
        .order_by(func.lower(User.display_name))
    ).all()


@router.get("/users", response_model=list[TenantMemberOut])
def list_users(ctx: TenantContext = Depends(require(Perm.MANAGE_USERS))):
    members = ctx.db.scalars(
        ctx.select(TenantUser).join(User).order_by(func.lower(User.display_name))
    ).all()
    return [_member_out(ctx.db, m) for m in members]


@router.post("/users", response_model=TenantMemberOut, status_code=201)
def create_user(body: UserCreateIn, ctx: TenantContext = Depends(require(Perm.MANAGE_USERS))):
    db = ctx.db
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        if not body.password:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail="Für neue Benutzer ist ein Initialpasswort erforderlich")
        user = User(email=body.email, display_name=body.display_name,
                    password_hash=hash_password(body.password), must_change_password=True)
        db.add(user)
        db.flush()
        audit(db, "user.create", principal=ctx.principal, tenant_id=ctx.tenant_id,
              entity_type="user", entity_id=user.id, ip=ctx.ip)
    elif db.scalar(ctx.select(TenantUser).where(TenantUser.user_id == user.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Benutzer ist bereits Mitglied")

    m = TenantUser(tenant_id=ctx.tenant_id, user_id=user.id, role_id=role_by_code(db, body.role).id)
    db.add(m)
    audit(db, "membership.add", principal=ctx.principal, tenant_id=ctx.tenant_id,
          entity_type="user", entity_id=user.id, ip=ctx.ip, details={"role": body.role})
    db.commit()
    db.refresh(m)
    return _member_out(db, m)


@router.patch("/users/{user_id}", response_model=TenantMemberOut)
def update_user(user_id: uuid.UUID, body: UserUpdateIn,
                ctx: TenantContext = Depends(require(Perm.MANAGE_USERS))):
    db = ctx.db
    m = db.scalar(ctx.select(TenantUser).where(TenantUser.user_id == user_id))
    if m is None:
        raise not_found()
    data = body.model_dump(exclude_unset=True)
    account_fields = {k for k in ("display_name", "password", "is_active") if data.get(k) is not None}

    if account_fields:
        # Kontodaten nur ändern, wenn der Benutzer ausschließlich diesem Mandanten gehört.
        if m.user.is_platform_admin or _other_tenant_count(db, user_id, ctx.tenant_id) > 0:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail="Benutzer gehört weiteren Mandanten an – Kontodaten nur durch Platform Admin änderbar",
            )
        if "display_name" in account_fields:
            m.user.display_name = data["display_name"]
        if "password" in account_fields:
            m.user.password_hash = hash_password(data["password"])
            m.user.must_change_password = True
            _kill_sessions(db, user_id)
        if "is_active" in account_fields:
            if not data["is_active"] and user_id == ctx.principal.user_id:
                raise HTTPException(status.HTTP_409_CONFLICT, detail="Eigenes Konto kann nicht deaktiviert werden")
            if not data["is_active"] and m.role.code == RoleCode.tenant_admin:
                _assert_not_last_admin(db, ctx.tenant_id, user_id)
            m.user.is_active = data["is_active"]
            if not m.user.is_active:
                _kill_sessions(db, user_id)

    if data.get("role") is not None and data["role"] != m.role.code:
        if m.role.code == RoleCode.tenant_admin:
            _assert_not_last_admin(db, ctx.tenant_id, user_id)
        m.role_id = role_by_code(db, data["role"]).id

    audit(db, "user.update", principal=ctx.principal, tenant_id=ctx.tenant_id, entity_type="user",
          entity_id=user_id, ip=ctx.ip, details={"fields": sorted(k for k, v in data.items() if v is not None)})
    db.commit()
    db.refresh(m)
    return _member_out(db, m)


@router.delete("/users/{user_id}", status_code=204)
def remove_user(user_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.MANAGE_USERS))):
    m = ctx.db.scalar(ctx.select(TenantUser).where(TenantUser.user_id == user_id))
    if m is None:
        raise not_found()
    if m.role.code == RoleCode.tenant_admin:
        _assert_not_last_admin(ctx.db, ctx.tenant_id, user_id)
    ctx.db.delete(m)
    audit(ctx.db, "membership.remove", principal=ctx.principal, tenant_id=ctx.tenant_id,
          entity_type="user", entity_id=user_id, ip=ctx.ip)
    ctx.db.commit()


# ======================================================================================
# Global (Platform Admin)
# ======================================================================================


def _user_out(user: User) -> UserOut:
    out = UserOut(
        id=user.id, email=user.email, display_name=user.display_name, is_platform_admin=user.is_platform_admin,
        is_active=user.is_active, must_change_password=user.must_change_password,
        last_login_at=user.last_login_at, created_at=user.created_at,
    )
    out.memberships = sorted(
        [
            MembershipOut(tenant_id=m.tenant_id, tenant_name=m.tenant.name,
                          customer_code=m.tenant.customer_code, tenant_status=m.tenant.status,
                          role=m.role.code)
            for m in user.memberships
        ],
        key=lambda x: x.tenant_name.lower(),
    )
    return out


@router.get("/admin/users", response_model=list[UserOut], tags=["Administration"])
def admin_list_users(db: DbSession = Depends(get_db), _: Principal = Depends(require_platform_admin)):
    return [_user_out(u) for u in db.scalars(select(User).order_by(func.lower(User.display_name))).all()]


@router.post("/admin/users", response_model=UserOut, status_code=201, tags=["Administration"])
def admin_create_user(body: UserAdminCreateIn, request: Request, db: DbSession = Depends(get_db),
                      principal: Principal = Depends(require_platform_admin)):
    if db.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="E-Mail ist bereits vergeben")
    user = User(email=body.email, display_name=body.display_name, password_hash=hash_password(body.password),
                is_platform_admin=body.is_platform_admin, must_change_password=True)
    db.add(user)
    db.flush()
    audit(db, "user.create", principal=principal, entity_type="user", entity_id=user.id,
          ip=client_ip(request), details={"platform_admin": body.is_platform_admin})
    db.commit()
    db.refresh(user)
    return _user_out(user)


def _get_user(db: DbSession, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found()
    return user


@router.patch("/admin/users/{user_id}", response_model=UserOut, tags=["Administration"])
def admin_update_user(user_id: uuid.UUID, body: UserAdminUpdateIn, request: Request,
                      db: DbSession = Depends(get_db), principal: Principal = Depends(require_platform_admin)):
    user = _get_user(db, user_id)
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if user.id == principal.user_id and (data.get("is_active") is False or data.get("is_platform_admin") is False):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Eigene Administratorrechte/Konto nicht änderbar")
    if "email" in data and db.scalar(select(User.id).where(User.email == data["email"], User.id != user.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="E-Mail ist bereits vergeben")
    if "password" in data:
        user.password_hash = hash_password(data.pop("password"))
        user.must_change_password = True
        _kill_sessions(db, user.id)
    for k, v in data.items():
        setattr(user, k, v)
    if data.get("is_active") is False:
        _kill_sessions(db, user.id)
    if data.get("is_active") is True:
        user.locked_until = None
        user.failed_login_count = 0
    audit(db, "user.update", principal=principal, entity_type="user", entity_id=user.id,
          ip=client_ip(request), details={"fields": sorted(body.model_dump(exclude_unset=True))})
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.delete("/admin/users/{user_id}", status_code=204, tags=["Administration"])
def admin_delete_user(user_id: uuid.UUID, request: Request, db: DbSession = Depends(get_db),
                      principal: Principal = Depends(require_platform_admin)):
    user = _get_user(db, user_id)
    if user.id == principal.user_id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Eigenes Konto kann nicht gelöscht werden")
    for m in user.memberships:
        if m.role.code == RoleCode.tenant_admin:
            _assert_not_last_admin(db, m.tenant_id, user.id)
    audit(db, "user.delete", principal=principal, entity_type="user", entity_id=user.id,
          ip=client_ip(request), details={"email": user.email})
    db.delete(user)
    db.commit()


@router.put("/admin/users/{user_id}/memberships", response_model=UserOut, tags=["Administration"])
def admin_set_membership(user_id: uuid.UUID, body: MembershipIn, request: Request,
                         db: DbSession = Depends(get_db), principal: Principal = Depends(require_platform_admin)):
    user = _get_user(db, user_id)
    if db.get(Tenant, body.tenant_id) is None:
        raise not_found()
    m = db.scalar(select(TenantUser).where(TenantUser.user_id == user.id, TenantUser.tenant_id == body.tenant_id))
    role = role_by_code(db, body.role)
    if m is None:
        db.add(TenantUser(tenant_id=body.tenant_id, user_id=user.id, role_id=role.id))
    else:
        if m.role.code == RoleCode.tenant_admin and body.role != RoleCode.tenant_admin:
            _assert_not_last_admin(db, body.tenant_id, user.id)
        m.role_id = role.id
    audit(db, "membership.set", principal=principal, tenant_id=body.tenant_id, entity_type="user",
          entity_id=user.id, ip=client_ip(request), details={"role": body.role})
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.delete("/admin/users/{user_id}/memberships/{tenant_id}", response_model=UserOut, tags=["Administration"])
def admin_remove_membership(user_id: uuid.UUID, tenant_id: uuid.UUID, request: Request,
                            db: DbSession = Depends(get_db), principal: Principal = Depends(require_platform_admin)):
    user = _get_user(db, user_id)
    m = db.scalar(select(TenantUser).where(TenantUser.user_id == user.id, TenantUser.tenant_id == tenant_id))
    if m is None:
        raise not_found()
    if m.role.code == RoleCode.tenant_admin:
        _assert_not_last_admin(db, tenant_id, user.id)
    db.delete(m)
    audit(db, "membership.remove", principal=principal, tenant_id=tenant_id, entity_type="user",
          entity_id=user.id, ip=client_ip(request))
    db.commit()
    db.refresh(user)
    return _user_out(user)
