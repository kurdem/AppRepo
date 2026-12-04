"""Hilfsfunktionen zum Auflösen von Benutzerreferenzen (Batch, ohne N+1)."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.models import User
from app.schemas.common import UserRef


def user_refs(db: DbSession, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, UserRef]:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    users = db.scalars(select(User).where(User.id.in_(wanted))).all()
    return {u.id: UserRef.model_validate(u) for u in users}
