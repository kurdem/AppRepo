"""Dashboard (je Mandant), mandantenübergreifende Übersicht und Volltextsuche."""

import json
import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.auth.principal import Principal, require_platform_admin
from app.core.db import get_db
from app.models import (
    Application,
    ApplicationDocument,
    ApplicationIssue,
    ApplicationSource,
    ApplicationTag,
    ApplicationVersion,
    Tenant,
    TenantUser,
    User,
    VersionPackaging,
)
from app.models.enums import OPEN_ISSUE_STATUSES, VersionStatus
from app.schemas.identity import TenantSettings
from app.services.validation import like_pattern
from app.services.versioning import version_key
from app.tenancy.context import Perm, TenantContext, require

router = APIRouter(tags=["Dashboard & Suche"])

LIST_LIMIT = 10


class AppRef(BaseModel):
    id: uuid.UUID
    name: str
    vendor: str
    status: str
    info: str | None = None


class VersionRef(BaseModel):
    id: uuid.UUID
    application_id: uuid.UUID
    application_name: str
    version: str
    status: str
    end_of_support_date: date | None


class KpiList(BaseModel):
    count: int
    items: list[Any]


class DashboardOut(BaseModel):
    application_count: int
    version_count: int
    open_issue_count: int
    without_owner: KpiList
    without_install_docs: KpiList
    without_current_version: KpiList
    with_open_issues: KpiList
    expiring_versions: KpiList
    recently_updated: list[AppRef]


def _ref(a: Application, info: str | None = None) -> AppRef:
    return AppRef(id=a.id, name=a.name, vendor=a.vendor, status=a.status, info=info)


def _kpi(items: list) -> KpiList:
    return KpiList(count=len(items), items=items[:LIST_LIMIT])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: TenantContext = Depends(require(Perm.READ))):
    db = ctx.db
    apps = db.scalars(ctx.apps().order_by(func.lower(Application.name))).all()
    versions = db.scalars(ctx.versions()).all()
    by_app: dict[uuid.UUID, list[ApplicationVersion]] = {}
    for v in versions:
        by_app.setdefault(v.application_id, []).append(v)

    open_issues = dict(db.execute(
        select(ApplicationIssue.application_id, func.count())
        .where(ApplicationIssue.tenant_id == ctx.tenant_id, ApplicationIssue.status.in_(OPEN_ISSUE_STATUSES),
               ApplicationIssue.application_id.in_([a.id for a in apps] or [uuid.UUID(int=0)]))
        .group_by(ApplicationIssue.application_id)
    ).all())

    warn_days = TenantSettings.from_raw(ctx.tenant.settings).eos_warning_days
    limit_date = date.today() + timedelta(days=warn_days)
    names = {a.id: a.name for a in apps}

    def has_install_docs(vs: list[ApplicationVersion]) -> bool:
        return any(v.install_command for v in vs)

    expiring = sorted(
        [v for v in versions
         if v.status in (VersionStatus.released, VersionStatus.deprecated)
         and (v.status == VersionStatus.deprecated
              or (v.end_of_support_date is not None and v.end_of_support_date <= limit_date))],
        key=lambda v: (v.end_of_support_date or date.min),
    )

    return DashboardOut(
        application_count=len(apps),
        version_count=len(versions),
        open_issue_count=sum(open_issues.values()),
        without_owner=_kpi([_ref(a) for a in apps if a.owner_user_id is None]),
        without_install_docs=_kpi([_ref(a) for a in apps if not has_install_docs(by_app.get(a.id, []))]),
        without_current_version=_kpi([
            _ref(a, max((v.version for v in by_app.get(a.id, [])), key=version_key, default=None))
            for a in apps
            if not any(v.status == VersionStatus.released for v in by_app.get(a.id, []))
        ]),
        with_open_issues=_kpi([_ref(a, f"{open_issues[a.id]} offen") for a in apps if a.id in open_issues]),
        expiring_versions=_kpi([
            VersionRef(id=v.id, application_id=v.application_id, application_name=names.get(v.application_id, ""),
                       version=v.version, status=v.status, end_of_support_date=v.end_of_support_date)
            for v in expiring
        ]),
        recently_updated=[_ref(a) for a in sorted(apps, key=lambda a: a.updated_at, reverse=True)[:LIST_LIMIT]],
    )


class TenantOverview(BaseModel):
    tenant_id: uuid.UUID
    name: str
    customer_code: str
    status: str
    user_count: int
    application_count: int
    version_count: int
    open_issue_count: int
    apps_without_owner: int
    last_change: Any = None


@router.get("/admin/overview", response_model=list[TenantOverview], tags=["Administration"])
def platform_overview(db: DbSession = Depends(get_db), _: Principal = Depends(require_platform_admin)):
    def grouped(stmt) -> dict:
        return dict(db.execute(stmt).all())

    users = grouped(select(TenantUser.tenant_id, func.count()).group_by(TenantUser.tenant_id))
    apps = grouped(select(Application.tenant_id, func.count()).group_by(Application.tenant_id))
    no_owner = grouped(select(Application.tenant_id, func.count())
                       .where(Application.owner_user_id.is_(None)).group_by(Application.tenant_id))
    last = grouped(select(Application.tenant_id, func.max(Application.updated_at)).group_by(Application.tenant_id))
    versions = grouped(select(ApplicationVersion.tenant_id, func.count()).group_by(ApplicationVersion.tenant_id))
    issues = grouped(select(ApplicationIssue.tenant_id, func.count())
                     .where(ApplicationIssue.status.in_(OPEN_ISSUE_STATUSES)).group_by(ApplicationIssue.tenant_id))
    return [
        TenantOverview(tenant_id=t.id, name=t.name, customer_code=t.customer_code, status=t.status,
                       user_count=users.get(t.id, 0), application_count=apps.get(t.id, 0),
                       version_count=versions.get(t.id, 0), open_issue_count=issues.get(t.id, 0),
                       apps_without_owner=no_owner.get(t.id, 0), last_change=last.get(t.id))
        for t in db.scalars(select(Tenant).order_by(func.lower(Tenant.name)))
    ]


# ======================================================================================
# Suche
# ======================================================================================


class SearchHit(BaseModel):
    type: str  # application | version | packaging | issue | document | source
    application_id: uuid.UUID
    application_name: str
    version_id: uuid.UUID | None = None
    version: str | None = None
    object_id: uuid.UUID
    title: str
    field: str
    snippet: str


class SearchOut(BaseModel):
    query: str
    total: int
    hits: list[SearchHit]


FIELD_LABELS = {
    "name": "Name", "vendor": "Hersteller", "category": "Kategorie", "description": "Beschreibung",
    "tags": "Tags", "owner": "Owner", "version": "Version", "vendor_build": "Build",
    "installer_file_name": "Installationsdatei", "install_command": "Installationsbefehl",
    "install_parameters": "Installationsparameter", "silent_install_parameters": "Silent-Parameter",
    "uninstall_command": "Deinstallationsbefehl", "uninstall_parameters": "Deinstallationsparameter",
    "repair_command": "Reparaturbefehl", "change_description": "Änderungsbeschreibung",
    "install_script": "Installationsskript", "uninstall_script": "Deinstallationsskript",
    "package_install_command": "Paket-Installationsbefehl", "package_uninstall_command": "Paket-Deinstallationsbefehl",
    "detection_rules": "Detection Rules", "mecm_notes": "MECM-Hinweise", "intune_notes": "Intune-Hinweise",
    "packaging_tools": "Tools", "title": "Titel", "error_message": "Fehlermeldung", "symptom": "Fehlerbild",
    "cause": "Ursache", "resolution": "Lösung", "workaround": "Workaround", "content": "Inhalt",
    "label": "Bezeichnung", "location": "Pfad/URL", "access_notes": "Zugriffshinweise",
}


def _snippet(text: str, term: str, width: int = 70) -> str:
    text = " ".join(str(text).split())
    pos = text.lower().find(term.lower())
    if pos < 0:
        return text[: width * 2]
    start = max(0, pos - width)
    end = min(len(text), pos + len(term) + width)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def _flatten(val: Any) -> str:
    """JSON-Felder (z. B. Detection Rules) als lesbaren Text darstellen."""
    if isinstance(val, dict):
        return " ".join(_flatten(v) for v in val.values() if v not in (None, "", [], {}))
    if isinstance(val, list):
        return " | ".join(_flatten(v) for v in val)
    return str(val)


def _first_match(obj: Any, fields: list[str], term: str) -> tuple[str, str] | None:
    for f in fields:
        val = getattr(obj, f, None)
        if val is None:
            continue
        sval = _flatten(val)
        if term.lower() in sval.lower():
            return f, sval
    return None


@router.get("/search", response_model=SearchOut)
def search(q: str = Query(..., min_length=2, max_length=200), limit: int = Query(20, ge=1, le=100),
           ctx: TenantContext = Depends(require(Perm.READ))):
    db = ctx.db
    p = like_pattern(q)
    term = q
    hits: list[SearchHit] = []
    app_ids_q = ctx.apps().with_only_columns(Application.id)
    ver_ids_q = ctx.versions().with_only_columns(ApplicationVersion.id)
    apps = {a.id: a for a in db.scalars(ctx.apps())}

    def app_name(aid: uuid.UUID) -> str:
        a = apps.get(aid)
        return f"{a.vendor} {a.name}" if a else ""

    # Applikationen
    app_fields = ["name", "vendor", "category", "description", "technical_contact", "business_contact",
                  "license_info"]
    stmt = ctx.apps().outerjoin(User, User.id == Application.owner_user_id).where(or_(
        *[getattr(Application, f).ilike(p) for f in app_fields],
        User.display_name.ilike(p),
        Application.id.in_(select(ApplicationTag.application_id).where(
            ApplicationTag.tenant_id == ctx.tenant_id, ApplicationTag.name.ilike(p))),
    )).limit(limit)
    for a in db.scalars(stmt):
        m = _first_match(a, app_fields, term)
        if m is None:
            tag = next((t.name for t in a.tags if term.lower() in t.name), None)
            m = ("tags", tag) if tag else ("owner", "")
        hits.append(SearchHit(type="application", application_id=a.id, application_name=app_name(a.id),
                              object_id=a.id, title=f"{a.vendor} {a.name}", field=FIELD_LABELS.get(m[0], m[0]),
                              snippet=_snippet(m[1], term)))

    # Versionen inkl. Installationsparameter
    v_fields = ["version", "vendor_build", "installer_file_name", "install_command", "install_parameters",
                "silent_install_parameters", "uninstall_command", "uninstall_parameters", "repair_command",
                "repair_parameters", "change_description"]
    versions_by_id: dict[uuid.UUID, ApplicationVersion] = {}
    for v in db.scalars(ctx.versions().where(or_(*[getattr(ApplicationVersion, f).ilike(p) for f in v_fields]))
                        .limit(limit)):
        versions_by_id[v.id] = v
        f, val = _first_match(v, v_fields, term) or ("version", v.version)
        hits.append(SearchHit(type="version", application_id=v.application_id,
                              application_name=app_name(v.application_id), version_id=v.id, version=v.version,
                              object_id=v.id, title=f"{app_name(v.application_id)} {v.version}",
                              field=FIELD_LABELS.get(f, f), snippet=_snippet(val, term)))

    def vinfo(vid: uuid.UUID) -> ApplicationVersion | None:
        if vid not in versions_by_id:
            versions_by_id[vid] = db.get(ApplicationVersion, vid)
        return versions_by_id[vid]

    # Paketierung (Skripte, Befehle, Detection Rules, Hinweise)
    pk_fields = ["install_script", "uninstall_script", "package_install_command", "package_uninstall_command",
                 "packaging_tools", "mecm_notes", "intune_notes"]
    stmt = ctx.select(VersionPackaging).where(VersionPackaging.version_id.in_(ver_ids_q), or_(
        *[getattr(VersionPackaging, f).ilike(p) for f in pk_fields],
        cast(VersionPackaging.detection_rules, Text).ilike(p),
        # Backslashes (Registry-Pfade) sind im JSON-Text escaped
        cast(VersionPackaging.detection_rules, Text).ilike(like_pattern(json.dumps(q)[1:-1])),
    )).limit(limit)
    for pk in db.scalars(stmt):
        v = vinfo(pk.version_id)
        f, val = _first_match(pk, pk_fields + ["detection_rules"], term) or ("detection_rules", "")
        hits.append(SearchHit(type="packaging", application_id=v.application_id,
                              application_name=app_name(v.application_id), version_id=v.id, version=v.version,
                              object_id=pk.id, title=f"Paketierung {app_name(v.application_id)} {v.version}",
                              field=FIELD_LABELS.get(f, f), snippet=_snippet(val, term)))

    # Probleme
    i_fields = ["title", "description", "symptom", "error_message", "cause", "resolution", "workaround"]
    stmt = ctx.select(ApplicationIssue).where(
        ApplicationIssue.application_id.in_(app_ids_q),
        or_(*[getattr(ApplicationIssue, f).ilike(p) for f in i_fields]))
    if ctx.restricted:
        stmt = stmt.where(or_(ApplicationIssue.version_id.is_(None), ApplicationIssue.version_id.in_(ver_ids_q)))
    for i in db.scalars(stmt.limit(limit)):
        f, val = _first_match(i, i_fields, term) or ("title", i.title)
        v = vinfo(i.version_id) if i.version_id else None
        hits.append(SearchHit(type="issue", application_id=i.application_id,
                              application_name=app_name(i.application_id), version_id=i.version_id,
                              version=v.version if v else None, object_id=i.id, title=i.title,
                              field=FIELD_LABELS.get(f, f), snippet=_snippet(val, term)))

    # Dokumentation
    stmt = ctx.select(ApplicationDocument).where(
        ApplicationDocument.application_id.in_(app_ids_q),
        or_(ApplicationDocument.title.ilike(p), ApplicationDocument.content.ilike(p)),
        or_(ApplicationDocument.version_id.is_(None), ApplicationDocument.version_id.in_(ver_ids_q)),
    )
    for d in db.scalars(stmt.limit(limit)):
        f, val = _first_match(d, ["title", "content"], term) or ("title", d.title)
        v = vinfo(d.version_id) if d.version_id else None
        hits.append(SearchHit(type="document", application_id=d.application_id,
                              application_name=app_name(d.application_id), version_id=d.version_id,
                              version=v.version if v else None, object_id=d.id, title=d.title,
                              field=FIELD_LABELS.get(f, f), snippet=_snippet(val, term)))

    # Quellen
    s_fields = ["label", "location", "description", "access_notes"]
    stmt = ctx.select(ApplicationSource).where(
        ApplicationSource.version_id.in_(ver_ids_q),
        or_(*[getattr(ApplicationSource, f).ilike(p) for f in s_fields]))
    for s in db.scalars(stmt.limit(limit)):
        v = vinfo(s.version_id)
        f, val = _first_match(s, s_fields, term) or ("label", s.label)
        hits.append(SearchHit(type="source", application_id=v.application_id,
                              application_name=app_name(v.application_id), version_id=v.id, version=v.version,
                              object_id=s.id, title=s.label, field=FIELD_LABELS.get(f, f),
                              snippet=_snippet(val, term)))

    return SearchOut(query=q, total=len(hits), hits=hits)
