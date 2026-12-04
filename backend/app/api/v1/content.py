"""Versionsbezogene Inhalte: Quellen, Probleme, Dokumentation/Installationsanleitung."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.models import (
    Application,
    ApplicationDocument,
    ApplicationIssue,
    ApplicationSource,
    ApplicationVersion,
)
from app.models.enums import GUIDE_KINDS, DocumentKind
from app.schemas.application import (
    DocumentCreateIn,
    DocumentIn,
    DocumentOut,
    GuideSectionIn,
    IssueIn,
    IssueOut,
    SourceIn,
    SourceOut,
)
from app.schemas.common import Page
from app.services.audit import apply_update, log_change, snapshot
from app.services.users import user_refs
from app.services.validation import like_pattern
from app.tenancy.context import Perm, TenantContext, not_found, require

router = APIRouter()

GUIDE_TITLES = {
    DocumentKind.preparation: "Vorbereitung",
    DocumentKind.prerequisites: "Voraussetzungen",
    DocumentKind.installation: "Installation",
    DocumentKind.configuration: "Konfiguration",
    DocumentKind.post_installation: "Nacharbeiten",
    DocumentKind.validation: "Validierung",
}


def _created(obj) -> dict:
    return {k: [None, v] for k, v in snapshot(obj).items() if v not in (None, "", [], {})}


def _deleted(obj) -> dict:
    return {k: [v, None] for k, v in snapshot(obj).items() if v not in (None, "", [], {})}


# ======================================================================================
# Quellen
# ======================================================================================


@router.get("/versions/{version_id}/sources", response_model=list[SourceOut], tags=["Quellen"])
def list_sources(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    ctx.get_version(version_id)
    return ctx.db.scalars(ctx.select(ApplicationSource).where(ApplicationSource.version_id == version_id)
                          .order_by(ApplicationSource.purpose, ApplicationSource.label)).all()


@router.post("/versions/{version_id}/sources", response_model=SourceOut, status_code=201, tags=["Quellen"])
def create_source(version_id: uuid.UUID, body: SourceIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    v = ctx.get_version(version_id)
    s = ApplicationSource(tenant_id=ctx.tenant_id, version_id=v.id, **body.model_dump())
    ctx.db.add(s)
    ctx.db.flush()
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="source", entity_id=s.id,
               action="create", summary=f"Quelle „{s.label}“ hinzugefügt", changes=_created(s))
    ctx.db.commit()
    return s


def _get_source(ctx: TenantContext, source_id: uuid.UUID):
    s = ctx.get(ApplicationSource, source_id)
    return s, ctx.get_version(s.version_id)


@router.get("/sources/{source_id}", response_model=SourceOut, tags=["Quellen"])
def get_source(source_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    return _get_source(ctx, source_id)[0]


@router.put("/sources/{source_id}", response_model=SourceOut, tags=["Quellen"])
def update_source(source_id: uuid.UUID, body: SourceIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    s, v = _get_source(ctx, source_id)
    changes = apply_update(ctx, s, body.model_dump())
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="source", entity_id=s.id,
               action="update", changes=changes, summary=f"Quelle „{s.label}“ geändert")
    ctx.db.commit()
    return s


@router.delete("/sources/{source_id}", status_code=204, tags=["Quellen"])
def delete_source(source_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.WRITE))):
    s, v = _get_source(ctx, source_id)
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="source", entity_id=s.id,
               action="delete", summary=f"Quelle „{s.label}“ entfernt", changes=_deleted(s))
    ctx.db.delete(s)
    ctx.db.commit()


# ======================================================================================
# Probleme
# ======================================================================================


def _issues_out(ctx: TenantContext, issues: list[ApplicationIssue]) -> list[IssueOut]:
    refs = user_refs(ctx.db, [i.responsible_user_id for i in issues])
    vids = {i.version_id for i in issues if i.version_id}
    aids = {i.application_id for i in issues}
    versions = {v.id: v.version for v in ctx.db.scalars(
        ctx.select(ApplicationVersion).where(ApplicationVersion.id.in_(vids)))} if vids else {}
    apps = {a.id: f"{a.vendor} {a.name}" for a in ctx.db.scalars(
        ctx.select(Application).where(Application.id.in_(aids)))} if aids else {}
    out = []
    for i in issues:
        item = IssueOut.model_validate(i)
        item.responsible = refs.get(i.responsible_user_id)
        item.version = versions.get(i.version_id)
        item.application_name = apps.get(i.application_id)
        out.append(item)
    return out


def _visible_issues(ctx: TenantContext):
    """Probleme sichtbarer Applikationen; für Read Only ohne Probleme nicht freigegebener Versionen."""
    stmt = ctx.select(ApplicationIssue).where(
        ApplicationIssue.application_id.in_(ctx.apps().with_only_columns(Application.id)))
    if ctx.restricted:
        stmt = stmt.where(or_(ApplicationIssue.version_id.is_(None),
                              ApplicationIssue.version_id.in_(ctx.versions().with_only_columns(ApplicationVersion.id))))
    return stmt


@router.get("/issues", response_model=Page[IssueOut], tags=["Probleme"])
def list_all_issues(
    q: str | None = Query(None, max_length=200),
    status_: list[str] = Query([], alias="status"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    ctx: TenantContext = Depends(require(Perm.READ)),
):
    stmt = _visible_issues(ctx)
    if q:
        p = like_pattern(q)
        stmt = stmt.where(or_(ApplicationIssue.title.ilike(p), ApplicationIssue.error_message.ilike(p),
                              ApplicationIssue.description.ilike(p), ApplicationIssue.symptom.ilike(p)))
    if status_:
        stmt = stmt.where(ApplicationIssue.status.in_(status_))
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = ctx.db.scalars(stmt.order_by(ApplicationIssue.updated_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=_issues_out(ctx, list(rows)), total=total, limit=limit, offset=offset)


@router.get("/applications/{app_id}/issues", response_model=list[IssueOut], tags=["Probleme"])
def list_app_issues(app_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    ctx.get_app(app_id)
    rows = ctx.db.scalars(_visible_issues(ctx).where(ApplicationIssue.application_id == app_id)
                          .order_by(ApplicationIssue.updated_at.desc())).all()
    return _issues_out(ctx, list(rows))


@router.get("/versions/{version_id}/issues", response_model=list[IssueOut], tags=["Probleme"])
def list_version_issues(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    """Probleme der Version plus versionsübergreifende Probleme der Applikation."""
    v = ctx.get_version(version_id)
    rows = ctx.db.scalars(
        _visible_issues(ctx).where(
            ApplicationIssue.application_id == v.application_id,
            or_(ApplicationIssue.version_id == v.id, ApplicationIssue.is_cross_version.is_(True)),
        ).order_by(ApplicationIssue.updated_at.desc())
    ).all()
    return _issues_out(ctx, list(rows))


def _validate_issue(ctx: TenantContext, app_id: uuid.UUID, body: IssueIn) -> None:
    ctx.check_member(body.responsible_user_id, "Verantwortlicher")
    if body.version_id:
        v = ctx.get_version(body.version_id)
        if v.application_id != app_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail="Version gehört nicht zu dieser Applikation")
    elif not body.is_cross_version:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="Version angeben oder Problem als versionsübergreifend markieren")


@router.post("/applications/{app_id}/issues", response_model=IssueOut, status_code=201, tags=["Probleme"])
def create_issue(app_id: uuid.UUID, body: IssueIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    app = ctx.get_app(app_id)
    _validate_issue(ctx, app.id, body)
    i = ApplicationIssue(tenant_id=ctx.tenant_id, application_id=app.id, **body.model_dump())
    ctx.db.add(i)
    ctx.db.flush()
    log_change(ctx, application_id=app.id, version_id=i.version_id, entity_type="issue", entity_id=i.id,
               action="create", summary=f"Problem „{i.title}“ erfasst", changes=_created(i))
    ctx.db.commit()
    return _issues_out(ctx, [i])[0]


def _get_issue(ctx: TenantContext, issue_id: uuid.UUID) -> ApplicationIssue:
    i = ctx.db.scalar(_visible_issues(ctx).where(ApplicationIssue.id == issue_id))
    if i is None:
        raise not_found()
    return i


@router.get("/issues/{issue_id}", response_model=IssueOut, tags=["Probleme"])
def get_issue(issue_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    return _issues_out(ctx, [_get_issue(ctx, issue_id)])[0]


@router.put("/issues/{issue_id}", response_model=IssueOut, tags=["Probleme"])
def update_issue(issue_id: uuid.UUID, body: IssueIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    i = _get_issue(ctx, issue_id)
    _validate_issue(ctx, i.application_id, body)
    changes = apply_update(ctx, i, body.model_dump())
    log_change(ctx, application_id=i.application_id, version_id=i.version_id, entity_type="issue",
               entity_id=i.id, action="update", changes=changes, summary=f"Problem „{i.title}“ geändert")
    ctx.db.commit()
    return _issues_out(ctx, [i])[0]


@router.delete("/issues/{issue_id}", status_code=204, tags=["Probleme"])
def delete_issue(issue_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.WRITE))):
    i = _get_issue(ctx, issue_id)
    log_change(ctx, application_id=i.application_id, version_id=i.version_id, entity_type="issue",
               entity_id=i.id, action="delete", summary=f"Problem „{i.title}“ gelöscht", changes=_deleted(i))
    ctx.db.delete(i)
    ctx.db.commit()


# ======================================================================================
# Dokumentation
# ======================================================================================


@router.get("/versions/{version_id}/guide", response_model=list[DocumentOut], tags=["Dokumentation"])
def get_guide(version_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    """Installationsanleitung: immer alle sechs Abschnitte (leere ohne ID)."""
    v = ctx.get_version(version_id)
    docs = {d.kind: d for d in ctx.db.scalars(ctx.select(ApplicationDocument).where(
        ApplicationDocument.version_id == v.id, ApplicationDocument.kind.in_(GUIDE_KINDS)))}
    out = []
    for n, kind in enumerate(GUIDE_KINDS):
        d = docs.get(kind)
        if d:
            out.append(DocumentOut.model_validate(d))
        else:
            out.append(DocumentOut(id=uuid.UUID(int=0), application_id=v.application_id, version_id=v.id,
                                   kind=kind, title=GUIDE_TITLES[kind], content="", sort_order=n,
                                   updated_at=v.updated_at))
    return out


@router.put("/versions/{version_id}/guide/{kind}", response_model=DocumentOut, tags=["Dokumentation"])
def put_guide_section(version_id: uuid.UUID, kind: DocumentKind, body: GuideSectionIn,
                      ctx: TenantContext = Depends(require(Perm.WRITE))):
    if kind == DocumentKind.general:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Kein Abschnitt der Installationsanleitung")
    v = ctx.get_version(version_id)
    d = ctx.db.scalar(ctx.select(ApplicationDocument).where(
        ApplicationDocument.version_id == v.id, ApplicationDocument.kind == kind))
    if d is None:
        d = ApplicationDocument(tenant_id=ctx.tenant_id, application_id=v.application_id, version_id=v.id,
                                kind=kind, title=GUIDE_TITLES[kind], content="",
                                sort_order=GUIDE_KINDS.index(kind))
        ctx.db.add(d)
        ctx.db.flush()
    changes = apply_update(ctx, d, {"content": body.content})
    log_change(ctx, application_id=v.application_id, version_id=v.id, entity_type="guide", entity_id=d.id,
               action="update", changes=changes,
               summary=f"Installationsanleitung {v.version}: {GUIDE_TITLES[kind]} geändert")
    ctx.db.commit()
    return d


@router.get("/applications/{app_id}/documents", response_model=list[DocumentOut], tags=["Dokumentation"])
def list_documents(app_id: uuid.UUID, version_id: uuid.UUID | None = None,
                   ctx: TenantContext = Depends(require(Perm.READ))):
    """Allgemeine Dokumente der Applikation (optional einer Version)."""
    ctx.get_app(app_id)
    stmt = ctx.select(ApplicationDocument).where(ApplicationDocument.application_id == app_id,
                                                 ApplicationDocument.kind == DocumentKind.general)
    if version_id:
        ctx.get_version(version_id)
        stmt = stmt.where(ApplicationDocument.version_id == version_id)
    elif ctx.restricted:
        stmt = stmt.where(or_(ApplicationDocument.version_id.is_(None), ApplicationDocument.version_id.in_(
            ctx.versions().with_only_columns(ApplicationVersion.id))))
    return ctx.db.scalars(stmt.order_by(ApplicationDocument.sort_order, ApplicationDocument.title)).all()


@router.post("/applications/{app_id}/documents", response_model=DocumentOut, status_code=201,
             tags=["Dokumentation"])
def create_document(app_id: uuid.UUID, body: DocumentCreateIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    app = ctx.get_app(app_id)
    if body.kind != DocumentKind.general:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="Abschnitte der Installationsanleitung über /versions/{id}/guide pflegen")
    if body.version_id:
        v = ctx.get_version(body.version_id)
        if v.application_id != app.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Version gehört nicht zur Applikation")
    d = ApplicationDocument(tenant_id=ctx.tenant_id, application_id=app.id, updated_by=ctx.principal.user_id,
                            **body.model_dump())
    ctx.db.add(d)
    ctx.db.flush()
    log_change(ctx, application_id=app.id, version_id=d.version_id, entity_type="document", entity_id=d.id,
               action="create", summary=f"Dokument „{d.title}“ angelegt")
    ctx.db.commit()
    return d


def _get_doc(ctx: TenantContext, doc_id: uuid.UUID) -> ApplicationDocument:
    d = ctx.get(ApplicationDocument, doc_id)
    ctx.get_app(d.application_id)
    if d.version_id:
        ctx.get_version(d.version_id)
    return d


@router.get("/documents/{doc_id}", response_model=DocumentOut, tags=["Dokumentation"])
def get_document(doc_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.READ))):
    return _get_doc(ctx, doc_id)


@router.put("/documents/{doc_id}", response_model=DocumentOut, tags=["Dokumentation"])
def update_document(doc_id: uuid.UUID, body: DocumentIn, ctx: TenantContext = Depends(require(Perm.WRITE))):
    d = _get_doc(ctx, doc_id)
    data = body.model_dump()
    if d.kind != DocumentKind.general:
        data.pop("title")  # Abschnittstitel sind fest
    changes = apply_update(ctx, d, data)
    log_change(ctx, application_id=d.application_id, version_id=d.version_id, entity_type="document",
               entity_id=d.id, action="update", changes=changes, summary=f"Dokument „{d.title}“ geändert")
    ctx.db.commit()
    return d


@router.delete("/documents/{doc_id}", status_code=204, tags=["Dokumentation"])
def delete_document(doc_id: uuid.UUID, ctx: TenantContext = Depends(require(Perm.WRITE))):
    d = _get_doc(ctx, doc_id)
    log_change(ctx, application_id=d.application_id, version_id=d.version_id, entity_type="document",
               entity_id=d.id, action="delete", summary=f"Dokument „{d.title}“ gelöscht")
    ctx.db.delete(d)
    ctx.db.commit()
