"""Mandantenkontext und Berechtigungen.

Jeder Zugriff auf mandantenspezifische Daten läuft über TenantContext. Der Kontext
* bestimmt den aktiven Mandanten (Header X-Tenant-ID bzw. aus dem API-Token),
* prüft die Mitgliedschaft und ermittelt die Rolle,
* erzwingt beim Laden den Mandantenfilter und – für Read Only – den Sichtbarkeitsfilter.
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session as DbSession

from app.auth.principal import Principal, get_principal, require_password_ok
from app.core.db import get_db
from app.models import (
    Application,
    ApplicationVersion,
    Tenant,
    TenantUser,
)
from app.models.enums import READ_ONLY_APP_STATUSES, READ_ONLY_VERSION_STATUSES, RoleCode

TENANT_HEADER = "X-Tenant-ID"
T = TypeVar("T")


class Perm(StrEnum):
    READ = "read"  # freigegebene Daten lesen
    READ_ALL = "read_all"  # auch Entwürfe/außer Betrieb lesen
    WRITE = "write"  # Fachdaten pflegen
    DELETE = "delete"  # Applikationen/Versionen löschen
    MANAGE_USERS = "manage_users"
    MANAGE_TENANT = "manage_tenant"  # Einstellungen, API-Tokens


ROLE_PERMISSIONS: dict[RoleCode, frozenset[Perm]] = {
    RoleCode.read_only: frozenset({Perm.READ}),
    RoleCode.app_manager: frozenset({Perm.READ, Perm.READ_ALL, Perm.WRITE}),
    RoleCode.tenant_admin: frozenset(Perm),
}


def not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden")


@dataclass
class TenantContext:
    db: DbSession
    principal: Principal
    tenant: Tenant
    role: RoleCode
    ip: str | None = None

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.tenant.id

    @property
    def perms(self) -> frozenset[Perm]:
        return ROLE_PERMISSIONS[self.role]

    def can(self, perm: Perm) -> bool:
        return perm in self.perms

    @property
    def restricted(self) -> bool:
        """True, wenn nur freigegebene Daten sichtbar sind (Read Only)."""
        return not self.can(Perm.READ_ALL)

    # ---- Abfragen mit erzwungenem Mandantenfilter -------------------------------------

    def select(self, model: type[T]) -> Select:
        """SELECT auf eine mandantenspezifische Tabelle, immer auf den Mandanten gefiltert."""
        return select(model).where(model.tenant_id == self.tenant_id)  # type: ignore[attr-defined]

    def apps(self) -> Select:
        stmt = self.select(Application)
        if self.restricted:
            stmt = stmt.where(Application.status.in_(READ_ONLY_APP_STATUSES))
        return stmt

    def versions(self) -> Select:
        stmt = self.select(ApplicationVersion).join(
            Application, Application.id == ApplicationVersion.application_id
        )
        if self.restricted:
            stmt = stmt.where(
                ApplicationVersion.status.in_(READ_ONLY_VERSION_STATUSES),
                Application.status.in_(READ_ONLY_APP_STATUSES),
            )
        return stmt

    def get(self, model: type[T], obj_id: uuid.UUID) -> T:
        """Lädt ein Objekt des Mandanten oder liefert 404 (auch für fremde IDs)."""
        obj = self.db.scalar(self.select(model).where(model.id == obj_id))  # type: ignore[attr-defined]
        if obj is None:
            raise not_found()
        return obj

    def get_app(self, app_id: uuid.UUID) -> Application:
        obj = self.db.scalar(self.apps().where(Application.id == app_id))
        if obj is None:
            raise not_found()
        return obj

    def get_version(self, version_id: uuid.UUID) -> ApplicationVersion:
        obj = self.db.scalar(self.versions().where(ApplicationVersion.id == version_id))
        if obj is None:
            raise not_found()
        return obj

    def check_member(self, user_id: uuid.UUID | None, field: str) -> None:
        """Stellt sicher, dass ein referenzierter Benutzer Mitglied dieses Mandanten ist."""
        if user_id is None:
            return
        exists = self.db.scalar(
            select(TenantUser.id).where(
                TenantUser.tenant_id == self.tenant_id, TenantUser.user_id == user_id
            )
        )
        if exists is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{field}: Benutzer gehört nicht zu diesem Mandanten",
            )


def _resolve(request: Request, principal: Principal, db: DbSession) -> TenantContext:
    from app.auth.principal import client_ip

    require_password_ok(principal)
    header = request.headers.get(TENANT_HEADER)
    ip = client_ip(request)

    if principal.api_token is not None:
        token = principal.api_token
        if header and header != str(token.tenant_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Token gilt nicht für diesen Mandanten")
        return TenantContext(db, principal, token.tenant, RoleCode(token.role.code), ip)

    if not header:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Header {TENANT_HEADER} fehlt")
    try:
        tenant_id = uuid.UUID(header)
    except ValueError:
        raise not_found() from None

    user = principal.user
    assert user is not None
    if user.is_platform_admin:
        tenant = db.get(Tenant, tenant_id)
        if tenant is None:
            raise not_found()
        return TenantContext(db, principal, tenant, RoleCode.tenant_admin, ip)

    membership = db.scalar(
        select(TenantUser).where(TenantUser.tenant_id == tenant_id, TenantUser.user_id == user.id)
    )
    if membership is None or membership.tenant.status != "active":
        raise not_found()
    return TenantContext(db, principal, membership.tenant, RoleCode(membership.role.code), ip)


def tenant_context(
    request: Request,
    principal: Principal = Depends(get_principal),
    db: DbSession = Depends(get_db),
) -> TenantContext:
    return _resolve(request, principal, db)


def require(perm: Perm):
    """FastAPI-Dependency: Tenant-Kontext mit geprüfter Berechtigung."""

    def dep(ctx: TenantContext = Depends(tenant_context)) -> TenantContext:
        if not ctx.can(perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung")
        return ctx

    return dep
