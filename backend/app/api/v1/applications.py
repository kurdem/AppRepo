"""Applikationen: Liste mit Filtern, CRUD, Tags, Änderungsverlauf."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import distinct, exists, func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.models import (
    Application,
    ApplicationChangeLog,
    ApplicationIssue,
    ApplicationTag,
    ApplicationVersion,
)
from app.models.base import utcnow
from app.models.enums import OPEN_ISSUE_STATUSES, READ_ONLY_VERSION_STATUSES
from app.schemas.application import ApplicationIn, ApplicationListItem, ApplicationOut, ChangeLogOut
from app.schemas.common import Page
from app.services.audit import apply_update, audit, log_change, snapshot
from app.services.users import user_refs
from app.services.validation import like_pattern
from app.services.versioning import version_key
from app.tenancy.context import Perm, TenantContext, require

router = APIRouter(prefix="/applications", tags=["Applikationen"])


def app_out(db: DbSession, app: Application) -> ApplicationOut:
    refs = user_refs(db, [app.owner_user_id, app.created_by, app.updated_by])
    out = ApplicationOut.model_validate(app)
    out.owner = refs.get(app.owner_user_id)
    out.created_by_user = refs.get(app.created_by)
    out.updated_by_user = refs.get(app.updated_by)
    return out


def _check_unique(ctx: TenantContext, body: ApplicationIn, exclude: uuid.UUID | None = None) -> None:
    stmt = ctx.select(Application).with_only_columns(Application.id).where(
        func.lower(Application.name) == body.name.lower(),
        func.lower(Application.vendor) == body.vendor.lower(),
    )
    if exclude:
        stmt = stmt.where(Application.id != exclude)
    if ctx.db.scalar(stmt):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail="Eine Applikation mit diesem Namen und Hersteller existiert bereits")


def _set_tags(ctx: TenantContext, app: Application, tags: list[str]) -> None:
    current = {t.name: t for t in app.tags}
    for name in set(current) - set(tags):
        app.tags.remove(current[name])
    for name in sorted(set(tags) - set(current)):
        app.tags.append(ApplicationTag(tenant_id=ctx.tenant_id, name=name))


def _select_app_ids(ctx: TenantContext, **f) -> object:
    """Baut die gefilterte Abfrage (wird für Liste und Zählung genutzt)."""
    stmt = ctx.apps()
    if f["q"]:
        p = like_pattern(f["q"])
        stmt = stmt.where(
            or_(
                Application.name.ilike(p),
                Application.vendor.ilike(p),
                Application.category.ilike(p),
                Application.description.ilike(p),
                exists().where(ApplicationTag.application_id == Application.id, ApplicationTag.name.ilike(p)),
            )
        )
    for col in ("vendor", "platform", "architecture", "status", "category"):
        if f[col]:
            stmt = stmt.where(getattr(Application, col).in_(f[col]))
    if f["owner_user_id"]:
        stmt = stmt.where(Application.owner_user_id == f["owner_user_id"])
    if f["without_owner"]:
        stmt = stmt.where(Application.owner_user_id.is_(None))
    if f["tag"]:
        stmt = stmt.where(
            exists().where(ApplicationTag.application_id == Application.id, ApplicationTag.name.in_(f["tag"]))
        )
    if f["version"]:
        vq = select(ApplicationVersion.id).where(
            ApplicationVersion.application_id == Application.id,
            ApplicationVersion.version.ilike(like_pattern(f["version"])),
        )
        if ctx.restricted:
            vq = vq.where(ApplicationVersion.status.in_(READ_ONLY_VERSION_STATUSES))
        stmt = stmt.where(vq.exists())
    if f["updated_after"]:
        stmt = stmt.where(Application.updated_at >= f["updated_after"])
    if f["updated_before"]:
        stmt = stmt.where(Application.updated_at <= f["updated_before"])
    if f["has_open_issues"] is not None:
        cond = exists().where(
            ApplicationIssue.application_id == Application.id,
            ApplicationIssue.status.in_(OPEN_ISSUE_STATUSES),
        )
        stmt = stmt.where(cond if f["has_open_issues"] else ~cond)
    return stmt


SORTS = {
    "name": func.lower(Application.name),
    "vendor": func.lower(Application.vendor),
    "updated_at": Application.updated_at,
    "status": Application.status,
}


@router.get("", response_model=Page[ApplicationListItem])
def list_applications(
    q: str | None = Query(None, max_length=200, description="Name, Hersteller, Kategorie, Beschreibung, Tags"),
    vendor: list[str] = Query([]),
    platform: list[str] = Query([]),
    architecture: list[str] = Query([]),
    status_: list[str] = Query([], alias="status"),
    category: list[str] = Query([]),
    tag: list[str] = Query([]),
    owner_user_id: uuid.UUID | None = None,
    without_owner: bool = False,
    version: str | None = Query(None, max_length=100),
    updated_after: datetime | None = None,
    updated_before: datetime | None = None,
    has_open_issues: bool | None = None,
    sort: Literal["name", "vendor", "updated_at", "status"] = "name",
    order: Literal["asc", "desc"] = "asc",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    ctx: TenantContext = Depends(require(Perm.READ)),
):
    stmt = _select_app_ids(
        ctx, q=q, vendor=vendor, platform=platform, architecture=architecture, status=status_,
        category=category, tag=tag, owner_user_id=owner_user_id, without_owner=without_owner,
        version=version, updated_after=updated_after, updated_before=updated_before,
        has_open_issues=has_open_issues,
    )
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery()))
    sort_col = SORTS[sort]
    apps = ctx.db.scalars(
        stmt.order_by(sort_col.desc() if order == "desc" else sort_col.asc(), Application.id)
        .limit(limit).offset(offset)
    ).all()
    return Page(items=list_items(ctx, apps), total=total or 0, limit=limit, offset=offset)


def list_items(ctx: TenantContext, apps: list[Application]) -> list[ApplicationListItem]:
    ids = [a.id for a in apps]
    versions: dict[uuid.UUID, list[str]] = {}
    issues: dict[uuid.UUID, int] = {}
    if ids:
        vq = ctx.versions().with_only_columns(ApplicationVersion.application_id, ApplicationVersion.version)
        for app_id, ver in ctx.db.execute(vq.where(ApplicationVersion.application_id.in_(ids))):
            versions.setdefault(app_id, []).append(ver)
        iq = (
            select(ApplicationIssue.application_id, func.count())
            .where(ApplicationIssue.tenant_id == ctx.tenant_id, ApplicationIssue.application_id.in_(ids),
                   ApplicationIssue.status.in_(OPEN_ISSUE_STATUSES))
            .group_by(ApplicationIssue.application_id)
        )
        issues = dict(ctx.db.execute(iq).all())
    refs = user_refs(ctx.db, [a.owner_user_id for a in apps])
    items = []
    for a in apps:
        vs = versions.get(a.id, [])
        items.append(
            ApplicationListItem(
                id=a.id, name=a.name, vendor=a.vendor, category=a.category, platform=a.platform,
                architecture=a.architecture, status=a.status, owner=refs.get(a.owner_user_id),
                tags=[t.name for t in a.tags], version_count=len(vs),
                latest_version=max(vs, key=version_key) if vs else None,
                open_issue_count=issues.get(a.id, 0), updated_at=a.updated_at,
            )
        )
    return items


@router.get("/facets")
def facets(ctx: TenantContext = Depends(require(Perm.READ))) -> dict[str, list[str]]:
    """Vorhandene Werte für Filter-Auswahllisten."""
    base = ctx.apps().subquery()
    vendors = ctx.db.scalars(select(distinct(base.c.vendor)).order_by(base.c.vendor)).all()
    cats = ctx.db.scalars(
        select(distinct(base.c.category)).where(base.c.category.is_not(None)).order_by(base.c.category)
    ).all()
    tags = ctx.db.scalars(
        select(distinct(ApplicationTag.name)).where(ApplicationTag.application_id.in_(select(base.c.id)))
        .order_by(ApplicationTag.name)
    ).all()
    return {"vendors": list(vendors), "categories": list(cats), "tags": list(tags)}


@router.post("", response_model=ApplicationOut, status_code=201)
def create_application(body: ApplicationIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    ctx.check_member(body.owner_user_id, "Owner")
    _check_unique(ctx, body)
    data = body.model_dump(exclude={"tags"})
    app = Application(tenant_id=ctx.tenant_id, created_by=ctx.principal.user_id,
                      updated_by=ctx.principal.user_id, **data)
    ctx.db.add(app)
    _set_tags(ctx, app, body.tags)
    ctx.db.flush()
    log_change(ctx, application_id=app.id, entity_type="application", entity_id=app.id, action="create",
               summary=f"Applikation „{app.name}“ angelegt", changes={"tags": [None, body.tags]} | {
                   k: [None, v] for k, v in snapshot(app).items() if v not in (None, "", [], {})})
    ctx.db.commit()
    return app_out(ctx.db, app)


@router.get("/{app_id}", response_model=ApplicationOut)
def get_application(app_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    return app_out(ctx.db, ctx.get_app(app_id))


@router.put("/{app_id}", response_model=ApplicationOut)
def update_application(app_id: uuid.UUID, body: ApplicationIn,
                       ctx: TenantContext = Depends(require(Perm.WRITE))):
    app = ctx.get_app(app_id)
    ctx.check_member(body.owner_user_id, "Owner")
    _check_unique(ctx, body, exclude=app.id)
    old_tags = sorted(t.name for t in app.tags)
    changes = apply_update(ctx, app, body.model_dump(exclude={"tags"}))
    _set_tags(ctx, app, body.tags)
    if old_tags != body.tags:
        changes["tags"] = [old_tags, body.tags]
        app.updated_at = utcnow()
    log_change(ctx, application_id=app.id, entity_type="application", entity_id=app.id, action="update",
               changes=changes, summary="Applikation geändert")
    ctx.db.commit()
    ctx.db.refresh(app)
    return app_out(ctx.db, app)


@router.delete("/{app_id}", status_code=204)
def delete_application(app_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.DELETE))):
    app = ctx.get_app(app_id)
    audit(ctx.db, "application.delete", principal=ctx.principal, tenant_id=ctx.tenant_id,
          entity_type="application", entity_id=app.id, ip=ctx.ip,
          details={"name": app.name, "vendor": app.vendor})
    ctx.db.delete(app)
    ctx.db.commit()


@router.get("/{app_id}/changelog", response_model=list[ChangeLogOut])
def changelog(app_id: uuid.UUID, version_id: uuid.UUID | None = None,
              limit: int = Query(200, ge=1, le=1000),
              ctx: TenantContext = Depends(require(Perm.READ))):
    ctx.get_app(app_id)
    stmt = ctx.select(ApplicationChangeLog).where(ApplicationChangeLog.application_id == app_id)
    if version_id:
        stmt = stmt.where(ApplicationChangeLog.version_id == version_id)
    if ctx.restricted:
        # Read Only sieht nur Einträge zu Applikation und freigegebenen Versionen
        stmt = stmt.where(or_(
            ApplicationChangeLog.version_id.is_(None),
            ApplicationChangeLog.version_id.in_(ctx.versions().with_only_columns(ApplicationVersion.id)),
        ))
    rows = ctx.db.scalars(stmt.order_by(ApplicationChangeLog.created_at.desc()).limit(limit)).all()
    refs = user_refs(ctx.db, [r.user_id for r in rows])
    out = []
    for r in rows:
        item = ChangeLogOut.model_validate(r)
        item.user = refs.get(r.user_id)
        out.append(item)
    return out
