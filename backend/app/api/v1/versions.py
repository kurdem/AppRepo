"""Versionen, Paketierungsinformationen und Abhängigkeiten."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.models import (
    Application,
    ApplicationDependency,
    ApplicationDocument,
    ApplicationIssue,
    ApplicationSource,
    ApplicationVersion,
    VersionPackaging,
)
from app.models.enums import GUIDE_KINDS, OPEN_ISSUE_STATUSES
from app.schemas.application import (
    DependencyIn,
    DependencyOut,
    PackagingIn,
    PackagingOut,
    VersionCreateIn,
    VersionIn,
    VersionListItem,
    VersionOut,
)
from app.schemas.common import Page
from app.services.audit import apply_update, audit, log_change, snapshot
from app.services.users import user_refs
from app.services.validation import like_pattern
from app.services.versioning import version_key
from app.tenancy.context import Perm, TenantContext, require

router = APIRouter(tags=["Versionen"])

# Felder, die beim Klonen einer Version übernommen werden
CLONE_FIELDS = [
    "installer_file_name", "installer_type", "install_command", "install_parameters",
    "silent_install_parameters", "uninstall_command", "uninstall_parameters", "repair_command",
    "repair_parameters", "reboot_behavior", "exit_codes",
]


def version_out(ctx: TenantContext, v: ApplicationVersion) -> VersionOut:
    out = VersionOut.model_validate(v)
    out.packager = user_refs(ctx.db, [v.packager_user_id]).get(v.packager_user_id)
    return out


def _open_issue_counts(ctx: TenantContext, versions: list[ApplicationVersion]) -> dict[uuid.UUID, int]:
    """Offene Probleme je Version (direkt zugeordnete + versionsübergreifende der App)."""
    if not versions:
        return {}
    app_ids = {v.application_id for v in versions}
    rows = ctx.db.execute(
        select(ApplicationIssue.application_id, ApplicationIssue.version_id, ApplicationIssue.is_cross_version)
        .where(ApplicationIssue.tenant_id == ctx.tenant_id, ApplicationIssue.application_id.in_(app_ids),
               ApplicationIssue.status.in_(OPEN_ISSUE_STATUSES))
    ).all()
    counts: dict[uuid.UUID, int] = {}
    for v in versions:
        counts[v.id] = sum(
            1 for a, vid, cross in rows if a == v.application_id and (vid == v.id or cross)
        )
    return counts


def _list_items(ctx: TenantContext, versions: list[ApplicationVersion], with_app: bool = False):
    counts = _open_issue_counts(ctx, versions)
    names = {}
    if with_app and versions:
        names = {a.id: (a.name, a.vendor) for a in ctx.db.scalars(
            ctx.select(Application).where(Application.id.in_({v.application_id for v in versions})))}
    items = []
    for v in versions:
        item = VersionListItem.model_validate(v)
        item.open_issue_count = counts.get(v.id, 0)
        if with_app:
            item.application_name, item.application_vendor = names.get(v.application_id, (None, None))
        items.append(item)
    return items


# ======================================================================================
# Versionen
# ======================================================================================


@router.get("/applications/{app_id}/versions", response_model=list[VersionListItem])
def list_app_versions(app_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    ctx.get_app(app_id)
    versions = ctx.db.scalars(ctx.versions().where(ApplicationVersion.application_id == app_id)).all()
    versions = sorted(versions, key=lambda v: version_key(v.version), reverse=True)
    return _list_items(ctx, versions)


@router.get("/versions", response_model=Page[VersionListItem])
def list_versions(
    q: str | None = Query(None, max_length=200, description="Applikation, Hersteller oder Version"),
    status_: list[str] = Query([], alias="status"),
    installer_type: list[str] = Query([]),
    eos_before: date | None = Query(None, description="Support-Ende vor Datum"),
    sort: Literal["application", "updated_at", "release_date", "end_of_support_date"] = "updated_at",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    ctx: TenantContext = Depends(require(Perm.READ)),
):
    stmt = ctx.versions()
    if q:
        p = like_pattern(q)
        stmt = stmt.where(or_(ApplicationVersion.version.ilike(p), ApplicationVersion.vendor_build.ilike(p),
                              Application.name.ilike(p), Application.vendor.ilike(p)))
    if status_:
        stmt = stmt.where(ApplicationVersion.status.in_(status_))
    if installer_type:
        stmt = stmt.where(ApplicationVersion.installer_type.in_(installer_type))
    if eos_before:
        stmt = stmt.where(ApplicationVersion.end_of_support_date < eos_before)
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = {
        "application": func.lower(Application.name),
        "updated_at": ApplicationVersion.updated_at,
        "release_date": ApplicationVersion.release_date,
        "end_of_support_date": ApplicationVersion.end_of_support_date,
    }[sort]
    col = col.desc().nulls_last() if order == "desc" else col.asc().nulls_last()
    versions = ctx.db.scalars(stmt.order_by(col, ApplicationVersion.id).limit(limit).offset(offset)).all()
    return Page(items=_list_items(ctx, list(versions), with_app=True), total=total, limit=limit, offset=offset)


def _check_version_unique(ctx: TenantContext, app_id: uuid.UUID, version: str, exclude=None) -> None:
    stmt = ctx.select(ApplicationVersion).with_only_columns(ApplicationVersion.id).where(
        ApplicationVersion.application_id == app_id, ApplicationVersion.version == version)
    if exclude:
        stmt = stmt.where(ApplicationVersion.id != exclude)
    if ctx.db.scalar(stmt):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Diese Version existiert bereits")


def _clone(ctx: TenantContext, src: ApplicationVersion, dst: ApplicationVersion) -> None:
    if src.packaging:
        data = {c.key: getattr(src.packaging, c.key) for c in VersionPackaging.__table__.columns
                if c.key not in ("id", "tenant_id", "version_id", "created_at", "updated_at")}
        ctx.db.add(VersionPackaging(tenant_id=ctx.tenant_id, version_id=dst.id, **data))
    for s in ctx.db.scalars(ctx.select(ApplicationSource).where(ApplicationSource.version_id == src.id)):
        data = {c.key: getattr(s, c.key) for c in ApplicationSource.__table__.columns
                if c.key not in ("id", "tenant_id", "version_id", "created_at", "updated_at", "sha256",
                                 "last_verified_at", "availability")}
        ctx.db.add(ApplicationSource(tenant_id=ctx.tenant_id, version_id=dst.id, **data))
    for d in ctx.db.scalars(ctx.select(ApplicationDependency).where(ApplicationDependency.version_id == src.id)):
        data = {c.key: getattr(d, c.key) for c in ApplicationDependency.__table__.columns
                if c.key not in ("id", "tenant_id", "version_id", "created_at", "updated_at")}
        ctx.db.add(ApplicationDependency(tenant_id=ctx.tenant_id, version_id=dst.id, **data))
    for doc in ctx.db.scalars(ctx.select(ApplicationDocument).where(
            ApplicationDocument.version_id == src.id, ApplicationDocument.kind.in_(GUIDE_KINDS))):
        ctx.db.add(ApplicationDocument(tenant_id=ctx.tenant_id, application_id=dst.application_id,
                                       version_id=dst.id, kind=doc.kind, title=doc.title,
                                       content=doc.content, sort_order=doc.sort_order))


@router.post("/applications/{app_id}/versions", response_model=VersionOut, status_code=201)
def create_version(app_id: uuid.UUID, body: VersionCreateIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    app = ctx.get_app(app_id)
    ctx.check_member(body.packager_user_id, "Paketierer")
    _check_version_unique(ctx, app.id, body.version)
    src = None
    if body.clone_from_version_id:
        src = ctx.get_version(body.clone_from_version_id)
        if src.application_id != app.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail="Vorlage-Version gehört zu einer anderen Applikation")
    data = body.model_dump(exclude={"clone_from_version_id"}, mode="json")
    explicit = body.model_fields_set
    if src:
        for f in CLONE_FIELDS:
            if f not in explicit:
                data[f] = getattr(src, f)
    for f in ("release_date", "packaging_date", "end_of_support_date"):
        data[f] = getattr(body, f)
    v = ApplicationVersion(tenant_id=ctx.tenant_id, application_id=app.id,
                           created_by=ctx.principal.user_id, updated_by=ctx.principal.user_id, **data)
    ctx.db.add(v)
    ctx.db.flush()
    if src:
        _clone(ctx, src, v)
    log_change(ctx, application_id=app.id, version_id=v.id, entity_type="version", entity_id=v.id,
               action="create", summary=f"Version {v.version} angelegt"
               + (f" (Vorlage: {src.version})" if src else ""),
               changes={k: [None, val] for k, val in snapshot(v).items() if val not in (None, "", [], {})})
    app.updated_at = v.created_at
    ctx.db.commit()
    return version_out(ctx, v)


@router.get("/versions/{version_id}", response_model=VersionOut)
def get_version(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    return version_out(ctx, ctx.get_version(version_id))


@router.put("/versions/{version_id}", response_model=VersionOut)
def update_version(version_id: uuid.UUID, body: VersionIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    v = ctx.get_version(version_id)
    ctx.check_member(body.packager_user_id, "Paketierer")
    _check_version_unique(ctx, v.application_id, body.version, exclude=v.id)
    data = body.model_dump(mode="json")
    for f in ("release_date", "packaging_date", "end_of_support_date"):
        data[f] = getattr(body, f)
    changes = apply_update(ctx, v, data)
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="version",
               entity_id=v.id, action="update", changes=changes, summary=f"Version {v.version} geändert")
    ctx.db.commit()
    ctx.db.refresh(v)
    return version_out(ctx, v)


@router.delete("/versions/{version_id}", status_code=204)
def delete_version(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.DELETE))):
    v = ctx.get_version(version_id)
    log_change(ctx, application_id=v.application_id, entity_type="version", entity_id=v.id,
               action="delete", summary=f"Version {v.version} gelöscht")
    audit(ctx.db, "version.delete", principal=ctx.principal, tenant_id=ctx.tenant_id,
          entity_type="version", entity_id=v.id, ip=ctx.ip, details={"version": v.version})
    ctx.db.delete(v)
    ctx.db.commit()


# ======================================================================================
# Paketierung
# ======================================================================================


@router.get("/versions/{version_id}/packaging", response_model=PackagingOut)
def get_packaging(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    v = ctx.get_version(version_id)
    if v.packaging is None:
        return PackagingOut(version_id=v.id)
    return PackagingOut.model_validate(v.packaging)


@router.put("/versions/{version_id}/packaging", response_model=PackagingOut)
def put_packaging(version_id: uuid.UUID, body: PackagingIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    v = ctx.get_version(version_id)
    data = body.model_dump(mode="json")
    if v.packaging is None:
        v.packaging = VersionPackaging(tenant_id=ctx.tenant_id, version_id=v.id)
        ctx.db.flush()
        action = "create"
    else:
        action = "update"
    changes = apply_update(ctx, v.packaging, data)
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="packaging",
               entity_id=v.packaging.id, action=action, changes=changes,
               summary=f"Paketierung {v.version} {'angelegt' if action == 'create' else 'geändert'}")
    ctx.db.commit()
    ctx.db.refresh(v.packaging)
    return PackagingOut.model_validate(v.packaging)


# ======================================================================================
# Abhängigkeiten
# ======================================================================================


def _dep_out(ctx: TenantContext, deps: list[ApplicationDependency]) -> list[DependencyOut]:
    ids = {d.depends_on_application_id for d in deps if d.depends_on_application_id}
    names = {}
    if ids:
        names = {a.id: f"{a.vendor} {a.name}" for a in ctx.db.scalars(
            ctx.select(Application).where(Application.id.in_(ids)))}
    out = []
    for d in deps:
        item = DependencyOut.model_validate(d)
        item.depends_on_application_name = names.get(d.depends_on_application_id)
        out.append(item)
    return out


def _check_dep_target(ctx: TenantContext, v: ApplicationVersion, body: DependencyIn) -> None:
    if body.depends_on_application_id:
        target = ctx.get(Application, body.depends_on_application_id)  # 404 bei fremdem Mandanten
        if target.id == v.application_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail="Eine Applikation kann nicht von sich selbst abhängen")


@router.get("/versions/{version_id}/dependencies", response_model=list[DependencyOut])
def list_dependencies(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    ctx.get_version(version_id)
    deps = ctx.db.scalars(ctx.select(ApplicationDependency)
                          .where(ApplicationDependency.version_id == version_id)
                          .order_by(ApplicationDependency.created_at)).all()
    return _dep_out(ctx, list(deps))


@router.post("/versions/{version_id}/dependencies", response_model=DependencyOut, status_code=201)
def create_dependency(version_id: uuid.UUID, body: DependencyIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    v = ctx.get_version(version_id)
    _check_dep_target(ctx, v, body)
    d = ApplicationDependency(tenant_id=ctx.tenant_id, version_id=v.id, **body.model_dump())
    ctx.db.add(d)
    ctx.db.flush()
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="dependency",
               entity_id=d.id, action="create", summary="Abhängigkeit hinzugefügt", changes={
                   k: [None, val] for k, val in snapshot(d).items() if val not in (None, "")})
    ctx.db.commit()
    return _dep_out(ctx, [d])[0]


def _get_dep(ctx: TenantContext, dep_id: uuid.UUID) -> tuple[ApplicationDependency, ApplicationVersion]:
    d = ctx.get(ApplicationDependency, dep_id)
    return d, ctx.get_version(d.version_id)


@router.put("/dependencies/{dep_id}", response_model=DependencyOut)
def update_dependency(dep_id: uuid.UUID, body: DependencyIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    d, v = _get_dep(ctx, dep_id)
    _check_dep_target(ctx, v, body)
    changes = apply_update(ctx, d, body.model_dump())
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="dependency",
               entity_id=d.id, action="update", changes=changes, summary="Abhängigkeit geändert")
    ctx.db.commit()
    return _dep_out(ctx, [d])[0]


@router.delete("/dependencies/{dep_id}", status_code=204)
def delete_dependency(dep_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.WRITE))):
    d, v = _get_dep(ctx, dep_id)
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="dependency",
               entity_id=d.id, action="delete", summary="Abhängigkeit entfernt", changes={
                   k: [val, None] for k, val in snapshot(d).items() if val not in (None, "")})
    ctx.db.delete(d)
    ctx.db.commit()
