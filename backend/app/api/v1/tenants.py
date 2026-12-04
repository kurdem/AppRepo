"""Mandantenverwaltung (Platform Admin) und Mandanteneinstellungen (Tenant Admin)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.principal import Principal, client_ip, require_platform_admin
from app.core.db import get_db
from app.models import Tenant
from app.schemas.identity import TenantIn, TenantOut, TenantSettings, TenantUpdate
from app.services.audit import audit
from app.tenancy.context import Perm, TenantContext, not_found, require

router = APIRouter(tags=["Mandanten"])


def _unique_code(db: DbSession, code: str, exclude: uuid.UUID | None = None) -> None:
    stmt = select(Tenant.id).where(func.lower(Tenant.customer_code) == code.lower())
    if exclude:
        stmt = stmt.where(Tenant.id != exclude)
    if db.scalar(stmt):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Kundenkennung ist bereits vergeben")


@router.get("/tenants", response_model=list[TenantOut])
def list_tenants(db: DbSession = Depends(get_db), _: Principal = Depends(require_platform_admin)):
    return db.scalars(select(Tenant).order_by(func.lower(Tenant.name))).all()


@router.post("/tenants", response_model=TenantOut, status_code=201)
def create_tenant(body: TenantIn, request: Request, db: DbSession = Depends(get_db),
                  principal: Principal = Depends(require_platform_admin)):
    _unique_code(db, body.customer_code)
    tenant = Tenant(**body.model_dump(), settings={})
    db.add(tenant)
    db.flush()
    audit(db, "tenant.create", principal=principal, tenant_id=tenant.id, entity_type="tenant",
          entity_id=tenant.id, ip=client_ip(request), details={"name": tenant.name})
    db.commit()
    return tenant


@router.get("/tenants/{tenant_id}", response_model=TenantOut)
def get_tenant(tenant_id: uuid.UUID, db: DbSession = Depends(get_db),
               _: Principal = Depends(require_platform_admin)):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise not_found()
    return tenant


@router.patch("/tenants/{tenant_id}", response_model=TenantOut)
def update_tenant(tenant_id: uuid.UUID, body: TenantUpdate, request: Request,
                  db: DbSession = Depends(get_db), principal: Principal = Depends(require_platform_admin)):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise not_found()
    data = body.model_dump(exclude_unset=True)
    for required in ("name", "customer_code", "status"):
        if required in data and data[required] is None:
            data.pop(required)
    if "customer_code" in data:
        _unique_code(db, data["customer_code"], exclude=tenant.id)
    for k, v in data.items():
        setattr(tenant, k, v)
    audit(db, "tenant.update", principal=principal, tenant_id=tenant.id, entity_type="tenant",
          entity_id=tenant.id, ip=client_ip(request), details={"fields": sorted(data)})
    db.commit()
    return tenant


@router.delete("/tenants/{tenant_id}", status_code=204)
def delete_tenant(tenant_id: uuid.UUID, request: Request, db: DbSession = Depends(get_db),
                  principal: Principal = Depends(require_platform_admin)):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise not_found()
    if tenant.status != "inactive":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail="Nur deaktivierte Mandanten können gelöscht werden")
    audit(db, "tenant.delete", principal=principal, entity_type="tenant", entity_id=tenant.id,
          ip=client_ip(request), details={"name": tenant.name, "customer_code": tenant.customer_code})
    db.delete(tenant)
    db.commit()


# ---- Mandanteneinstellungen (aktiver Mandant) -----------------------------------------


@router.get("/tenant", response_model=TenantOut, tags=["Einstellungen"])
def current_tenant(ctx: TenantContext = Depends(require(Perm.READ))):
    return ctx.tenant


@router.get("/settings", response_model=TenantSettings, tags=["Einstellungen"])
def get_settings_(ctx: TenantContext = Depends(require(Perm.READ))):
    return TenantSettings.from_raw(ctx.tenant.settings)


@router.put("/settings", response_model=TenantSettings, tags=["Einstellungen"])
def put_settings(body: TenantSettings, ctx: TenantContext = Depends(require(Perm.MANAGE_TENANT))):
    ctx.tenant.settings = body.model_dump()
    audit(ctx.db, "tenant.settings", principal=ctx.principal, tenant_id=ctx.tenant_id, ip=ctx.ip)
    ctx.db.commit()
    return body
