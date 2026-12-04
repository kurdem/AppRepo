import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.services.validation import strip_str

Name = Annotated[str, BeforeValidator(strip_str), Field(min_length=1, max_length=200)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Input(BaseModel):
    """Basis für Eingaben: unbekannte Felder (z. B. tenant_id) werden abgelehnt."""

    model_config = ConfigDict(extra="forbid")


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class UserRef(ORM):
    id: uuid.UUID
    display_name: str
    email: str
