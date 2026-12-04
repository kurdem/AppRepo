"""Automatisierungs-Endpunkte (nur lesend). Gleiche Auth- und Mandantenregeln wie die übrige API."""

import json
import uuid
from typing import Literal

import yaml
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.models import Application
from app.models.enums import VersionStatus
from app.tenancy.context import Perm, TenantContext, require

from .export import catalog, envelope, version_vars

router = APIRouter(prefix="/automation", tags=["Automatisierung (Ansible)"])


class _Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper: yaml.SafeDumper, data: str):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_presenter)


def _render(data: dict, fmt: str) -> Response:
    if fmt == "yaml":
        body = yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=200)
        return Response(body, media_type="application/yaml; charset=utf-8")
    return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json")


@router.get("/versions/{version_id}", summary="Version als Ansible-Variablen")
def export_version(version_id: uuid.UUID, format: Literal["json", "yaml"] = "json",
                   ctx: TenantContext = Depends(require(Perm.READ))) -> Response:
    v = ctx.get_version(version_id)
    app = ctx.db.get(Application, v.application_id)
    return _render(envelope(ctx, "application", version_vars(ctx, app, v)), format)


@router.get("/catalog", summary="Alle Versionen eines Status als Ansible-Variablen")
def export_catalog(
    format: Literal["json", "yaml"] = "json",
    status: list[VersionStatus] = Query([VersionStatus.released]),
    ctx: TenantContext = Depends(require(Perm.READ)),
) -> Response:
    return _render(envelope(ctx, "applications", catalog(ctx, [s.value for s in status])), format)
