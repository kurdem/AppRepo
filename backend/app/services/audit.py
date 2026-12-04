"""Audit-Log (sicherheitsrelevante Ereignisse) und fachlicher Änderungsverlauf."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session as DbSession

from app.auth.principal import Principal
from app.models import ApplicationChangeLog, AuditLog
from app.tenancy.context import TenantContext

# Felder, die nie in den Änderungsverlauf geschrieben werden.
_IGNORED = {"id", "tenant_id", "created_at", "updated_at", "created_by", "updated_by"}


def audit(
    db: DbSession,
    action: str,
    *,
    principal: Principal | None = None,
    tenant_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    ip: str | None = None,
    details: dict[str, Any] | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id or (principal.user_id if principal else None),
            api_token_id=principal.api_token_id if principal else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            ip=ip,
            details=details or {},
        )
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _trim(value: Any) -> Any:
    if isinstance(value, str) and len(value) > 2000:
        return value[:2000] + " …[gekürzt]"
    return value


def snapshot(obj: Any) -> dict[str, Any]:
    return {
        col.key: _jsonable(getattr(obj, col.key))
        for col in obj.__table__.columns
        if col.key not in _IGNORED
    }


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    return {
        k: [_trim(before.get(k)), _trim(v)] for k, v in after.items() if before.get(k) != v
    }


def log_change(
    ctx: TenantContext,
    *,
    application_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    version_id: uuid.UUID | None = None,
    changes: dict[str, Any] | None = None,
    summary: str | None = None,
) -> None:
    if action == "update" and not changes:
        return
    ctx.db.add(
        ApplicationChangeLog(
            tenant_id=ctx.tenant_id,
            application_id=application_id,
            version_id=version_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            summary=summary[:300] if summary else None,
            changes=changes or {},
            user_id=ctx.principal.user_id,
            api_token_id=ctx.principal.api_token_id,
        )
    )


def apply_update(ctx: TenantContext, obj: Any, data: dict[str, Any]) -> dict[str, list[Any]]:
    """Setzt Felder, liefert den Diff. Setzt updated_by, falls vorhanden."""
    before = snapshot(obj)
    for key, value in data.items():
        setattr(obj, key, value)
    if hasattr(obj, "updated_by") and ctx.principal.user_id:
        obj.updated_by = ctx.principal.user_id
    return diff(before, snapshot(obj))
