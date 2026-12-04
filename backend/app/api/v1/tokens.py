"""API-Tokens für Automatisierung (Ansible) und Audit-Log."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.api.v1.users import role_by_code
from app.auth.principal import Principal, require_platform_admin
from app.core.db import get_db
from app.core.security import new_api_token, sha256
from app.models import ApiToken, AuditLog, User
from app.models.base import utcnow
from app.schemas.identity import ApiTokenCreated, ApiTokenIn, ApiTokenOut, AuditOut
from app.services.audit import audit
from app.tenancy.context import Perm, TenantContext, require

router = APIRouter(tags=["API-Tokens & Audit"])


def _out(t: ApiToken) -> dict:
    return {**{c: getattr(t, c) for c in ("id", "name", "prefix", "created_at", "expires_at",
                                          "last_used_at", "revoked_at")}, "role": t.role.code}


@router.get("/api-tokens", response_model=list[ApiTokenOut])
def list_tokens(ctx: TenantContext = Depends(require(Perm.MANAGE_TENANT))):
    tokens = ctx.db.scalars(ctx.select(ApiToken).order_by(ApiToken.created_at.desc())).all()
    return [_out(t) for t in tokens]


@router.post("/api-tokens", response_model=ApiTokenCreated, status_code=201)
def create_token(body: ApiTokenIn, ctx: TenantContext = Depends(require(Perm.MANAGE_TENANT))):
    raw, prefix = new_api_token()
    token = ApiToken(tenant_id=ctx.tenant_id, name=body.name, prefix=prefix, token_hash=sha256(raw),
                     role_id=role_by_code(ctx.db, body.role).id, expires_at=body.expires_at,
                     created_by=ctx.principal.user_id)
    ctx.db.add(token)
    ctx.db.flush()
    audit(ctx.db, "api_token.create", principal=ctx.principal, tenant_id=ctx.tenant_id,
          entity_type="api_token", entity_id=token.id, ip=ctx.ip, details={"role": body.role})
    ctx.db.commit()
    ctx.db.refresh(token)
    return {**_out(token), "token": raw}


@router.delete("/api-tokens/{token_id}", status_code=204)
def revoke_token(token_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.MANAGE_TENANT))):
    token = ctx.get(ApiToken, token_id)
    if token.revoked_at is None:
        token.revoked_at = utcnow()
        audit(ctx.db, "api_token.revoke", principal=ctx.principal, tenant_id=ctx.tenant_id,
              entity_type="api_token", entity_id=token.id, ip=ctx.ip)
        ctx.db.commit()


def _audit_rows(db: DbSession, stmt, limit: int, offset: int) -> list[dict]:
    rows = db.execute(
        stmt.add_columns(User.email).outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return [{**AuditOut.model_validate(r[0]).model_dump(), "user_email": r[1]} for r in rows]


@router.get("/audit", response_model=list[AuditOut])
def tenant_audit(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                 ctx: TenantContext = Depends(require(Perm.MANAGE_TENANT))):
    return _audit_rows(ctx.db, select(AuditLog).where(AuditLog.tenant_id == ctx.tenant_id), limit, offset)


@router.get("/admin/audit", response_model=list[AuditOut], tags=["Administration"])
def platform_audit(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                   tenant_id: uuid.UUID | None = None, db: DbSession = Depends(get_db),
                   _: Principal = Depends(require_platform_admin)):
    stmt = select(AuditLog)
    if tenant_id:
        stmt = stmt.where(AuditLog.tenant_id == tenant_id)
    return _audit_rows(db, stmt, limit, offset)

