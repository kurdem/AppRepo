"""Stammdaten und initialer Administrator."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import Role, User
from app.models.enums import RoleCode

log = logging.getLogger("apprepo")

ROLES = {
    RoleCode.tenant_admin: ("Tenant Administrator", "Verwaltung des Mandanten, seiner Benutzer und Applikationen"),
    RoleCode.app_manager: ("Application Manager", "Pflege von Applikationen, Versionen, Doku, Problemen"),
    RoleCode.read_only: ("Read Only", "Lesender Zugriff auf freigegebene Applikationen"),
}


def ensure_roles(db: DbSession) -> None:
    existing = set(db.scalars(select(Role.code)))
    for code, (name, desc) in ROLES.items():
        if code not in existing:
            db.add(Role(code=code, name=name, description=desc))
    db.commit()


def ensure_bootstrap_admin(db: DbSession) -> None:
    s = get_settings()
    if not (s.bootstrap_admin_email and s.bootstrap_admin_password):
        return
    if db.scalar(select(func.count()).select_from(User)):
        return
    db.add(User(email=s.bootstrap_admin_email.strip().lower(), display_name="Platform Administrator",
                password_hash=hash_password(s.bootstrap_admin_password), is_platform_admin=True,
                must_change_password=True))
    db.commit()
    log.warning("Initialer Platform Administrator %s angelegt – Passwort beim ersten Login ändern.",
                s.bootstrap_admin_email)
