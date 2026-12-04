"""Abbildung des internen Datenmodells auf das stabile Austauschformat für Ansible.

Schema-Version 1. Änderungen am internen Modell werden hier abgefangen, damit Playbooks,
die dieses Format lesen, nicht brechen. Inkompatible Änderungen erhöhen SCHEMA_VERSION.
"""

from datetime import UTC, datetime
from typing import Any

from app.models import (
    Application,
    ApplicationDependency,
    ApplicationSource,
    ApplicationVersion,
    User,
)
from app.tenancy.context import TenantContext

SCHEMA_VERSION = 1


def _owner(ctx: TenantContext, app: Application) -> dict[str, str] | None:
    if not app.owner_user_id:
        return None
    u = ctx.db.get(User, app.owner_user_id)
    return {"name": u.display_name, "email": u.email} if u else None


def version_vars(ctx: TenantContext, app: Application, v: ApplicationVersion) -> dict[str, Any]:
    pk = v.packaging
    deps = ctx.db.scalars(ctx.select(ApplicationDependency).where(ApplicationDependency.version_id == v.id)).all()
    dep_apps = {a.id: a for a in ctx.db.scalars(ctx.select(Application).where(
        Application.id.in_([d.depends_on_application_id for d in deps if d.depends_on_application_id])))}
    sources = ctx.db.scalars(ctx.select(ApplicationSource).where(ApplicationSource.version_id == v.id)
                             .order_by(ApplicationSource.purpose, ApplicationSource.label)).all()
    owner = _owner(ctx, app)

    return {
        # Flache Kernfelder (direkt als Ansible-Variablen nutzbar)
        "id": str(app.id),
        "version_id": str(v.id),
        "name": app.name,
        "vendor": app.vendor,
        "version": v.version,
        "installer_type": v.installer_type,
        "install_command": v.install_command,
        "uninstall_command": v.uninstall_command,
        "detection_method": pk.detection_method if pk else None,
        "owner": owner["email"] if owner else None,
        # Details
        "application": {
            "category": app.category,
            "platform": app.platform,
            "architecture": app.architecture,
            "status": app.status,
            "tags": [t.name for t in app.tags],
            "owner": owner,
            "technical_contact": app.technical_contact,
            "vendor_website": app.vendor_website,
            "support_url": app.support_url,
        },
        "release": {
            "vendor_build": v.vendor_build,
            "status": v.status,
            "release_date": v.release_date.isoformat() if v.release_date else None,
            "packaging_date": v.packaging_date.isoformat() if v.packaging_date else None,
            "end_of_support_date": v.end_of_support_date.isoformat() if v.end_of_support_date else None,
        },
        "installer": {
            "file_name": v.installer_file_name,
            "type": v.installer_type,
            "install_command": v.install_command,
            "install_parameters": v.install_parameters,
            "silent_install_parameters": v.silent_install_parameters,
            "uninstall_command": v.uninstall_command,
            "uninstall_parameters": v.uninstall_parameters,
            "repair_command": v.repair_command,
            "repair_parameters": v.repair_parameters,
        },
        "reboot_behavior": v.reboot_behavior,
        "exit_codes": v.exit_codes or [],
        "packaging": {
            "method": pk.packaging_method if pk else None,
            "tools": pk.packaging_tools if pk else None,
            "psadt_version": pk.psadt_version if pk else None,
            "install_command": pk.package_install_command if pk else None,
            "uninstall_command": pk.package_uninstall_command if pk else None,
            "install_script": pk.install_script if pk else None,
            "uninstall_script": pk.uninstall_script if pk else None,
        },
        "detection": {
            "method": pk.detection_method if pk else None,
            "rules": (pk.detection_rules if pk else None) or [],
        },
        "requirements": (pk.requirements if pk else None) or {},
        "dependencies": [
            {
                "application_id": str(d.depends_on_application_id) if d.depends_on_application_id else None,
                "name": (f"{dep_apps[d.depends_on_application_id].vendor} "
                         f"{dep_apps[d.depends_on_application_id].name}")
                if d.depends_on_application_id in dep_apps else d.external_name,
                "min_version": d.min_version,
                "type": d.dependency_type,
                "auto_install": d.auto_install,
            }
            for d in deps
        ],
        "sources": [
            {
                "label": s.label,
                "type": s.source_type,
                "location": s.location,
                "purpose": s.purpose,
                "content": s.content_kind,
                "availability": s.availability,
                "sha256": s.sha256,
            }
            for s in sources
        ],
        "mecm": {
            "deployment_type": pk.mecm_deployment_type if pk else None,
            "install_behavior": pk.mecm_install_behavior if pk else None,
            "logon_requirement": pk.mecm_logon_requirement if pk else None,
            "user_interaction": pk.mecm_user_interaction if pk else None,
            "max_runtime_minutes": pk.mecm_max_runtime_minutes if pk else None,
            "estimated_runtime_minutes": pk.mecm_estimated_runtime_minutes if pk else None,
        },
        "intune": {
            "install_context": pk.intune_install_context if pk else None,
            "restart_behavior": pk.intune_restart_behavior if pk else None,
            "assignment_profiles": (pk.intune_assignment_profiles if pk else None) or [],
        },
    }


def envelope(ctx: TenantContext, payload_key: str, payload: Any) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "tenant": {"id": str(ctx.tenant.id), "customer_code": ctx.tenant.customer_code, "name": ctx.tenant.name},
        payload_key: payload,
    }


def catalog(ctx: TenantContext, statuses: list[str]) -> list[dict[str, Any]]:
    rows = ctx.db.execute(
        ctx.versions().add_columns(Application).where(ApplicationVersion.status.in_(statuses))
        .order_by(Application.vendor, Application.name, ApplicationVersion.version)
    ).all()
    return [version_vars(ctx, app, v) for v, app in rows]

