import re
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, Field, field_validator

from app.core.config import get_settings
from app.models.enums import RoleCode, TenantStatus
from app.schemas.common import ORM, Input, Name
from app.services.validation import OptStr, strip_str


def _lower(v: object) -> object:
    return v.strip().lower() if isinstance(v, str) else v


def _check_email(v: str) -> str:
    # Bewusst einfache Prüfung: interne Domains (z. B. AD-UPN user@firma.local) müssen möglich sein.
    if not _EMAIL_RE.match(v):
        raise ValueError("Ungültige E-Mail-Adresse")
    return v


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Email = Annotated[str, BeforeValidator(_lower), Field(max_length=320), AfterValidator(_check_email)]
OptEmail = Annotated[
    str | None, BeforeValidator(lambda v: _lower(v) or None), Field(max_length=320),
    AfterValidator(lambda v: _check_email(v) if v else v),
]
CustomerCode = Annotated[
    str, BeforeValidator(strip_str), Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
]


class PasswordMixin:
    @staticmethod
    def check_password(v: str | None) -> str | None:
        if v is None:
            return v
        if len(v) < get_settings().password_min_length:
            raise ValueError(
                f"Passwort muss mindestens {get_settings().password_min_length} Zeichen lang sein."
            )
        if len(v) > 256:
            raise ValueError("Passwort ist zu lang.")
        return v


# ---- Auth ------------------------------------------------------------------------------


class LoginIn(Input):
    email: Email
    password: str = Field(max_length=256)


class PasswordChangeIn(Input, PasswordMixin):
    current_password: str = Field(max_length=256)
    new_password: str

    _v = field_validator("new_password")(PasswordMixin.check_password)


class MembershipOut(ORM):
    tenant_id: uuid.UUID
    tenant_name: str
    customer_code: str
    tenant_status: str
    role: RoleCode


class MeOut(ORM):
    id: uuid.UUID
    email: str
    display_name: str
    is_platform_admin: bool
    must_change_password: bool
    memberships: list[MembershipOut]
    csrf_token: str | None = None


# ---- Tenants ---------------------------------------------------------------------------


class TenantIn(Input):
    name: Name
    customer_code: CustomerCode
    description: OptStr = None
    contact_name: OptStr = Field(None, max_length=200)
    contact_email: OptEmail = None
    contact_phone: OptStr = Field(None, max_length=50)
    status: TenantStatus = TenantStatus.active


class TenantUpdate(Input):
    name: Name | None = None
    customer_code: CustomerCode | None = None
    description: OptStr = None
    contact_name: OptStr = Field(None, max_length=200)
    contact_email: OptEmail = None
    contact_phone: OptStr = Field(None, max_length=50)
    status: TenantStatus | None = None


class TenantOut(ORM):
    id: uuid.UUID
    name: str
    customer_code: str
    description: str | None
    contact_name: str | None
    contact_email: str | None
    contact_phone: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class TenantSettings(Input):
    """Mandantenspezifische Einstellungen (in tenants.settings gespeichert)."""

    categories: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=200
    )
    default_platform: str = "windows"
    default_architecture: str = "x64"
    default_psadt_version: OptStr = Field(None, max_length=50)
    intune_assignment_profiles: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=200
    )
    eos_warning_days: int = Field(90, ge=0, le=3650)

    @classmethod
    def from_raw(cls, raw: dict[str, Any] | None) -> "TenantSettings":
        return cls.model_validate({k: v for k, v in (raw or {}).items() if k in cls.model_fields})


# ---- Users -----------------------------------------------------------------------------


class UserCreateIn(Input, PasswordMixin):
    """Anlage durch Tenant Admin (im aktiven Mandanten) oder Platform Admin."""

    email: Email
    display_name: Name
    password: str | None = None
    role: RoleCode = RoleCode.read_only

    _v = field_validator("password")(PasswordMixin.check_password)


class UserAdminCreateIn(Input, PasswordMixin):
    email: Email
    display_name: Name
    password: str
    is_platform_admin: bool = False

    _v = field_validator("password")(PasswordMixin.check_password)


class UserUpdateIn(Input, PasswordMixin):
    display_name: Name | None = None
    password: str | None = None
    is_active: bool | None = None
    role: RoleCode | None = None

    _v = field_validator("password")(PasswordMixin.check_password)


class UserAdminUpdateIn(Input, PasswordMixin):
    display_name: Name | None = None
    email: Email | None = None
    password: str | None = None
    is_active: bool | None = None
    is_platform_admin: bool | None = None

    _v = field_validator("password")(PasswordMixin.check_password)


class MembershipIn(Input):
    tenant_id: uuid.UUID
    role: RoleCode


class TenantMemberOut(ORM):
    user_id: uuid.UUID
    email: str
    display_name: str
    is_active: bool
    role: RoleCode
    last_login_at: datetime | None
    other_tenant_count: int  # >0: Benutzer gehört weiteren Mandanten an (eingeschränkt änderbar)


class UserOut(ORM):
    id: uuid.UUID
    email: str
    display_name: str
    is_platform_admin: bool
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    created_at: datetime
    memberships: list[MembershipOut] = []


# ---- API-Tokens ------------------------------------------------------------------------


class ApiTokenIn(Input):
    name: Name
    role: RoleCode = RoleCode.read_only
    expires_at: datetime | None = None

    @field_validator("role")
    @classmethod
    def _no_admin(cls, v: RoleCode) -> RoleCode:
        if v == RoleCode.tenant_admin:
            raise ValueError("API-Tokens dürfen nur Read Only oder Application Manager sein.")
        return v


class ApiTokenOut(ORM):
    id: uuid.UUID
    name: str
    prefix: str
    role: RoleCode
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiTokenCreated(ApiTokenOut):
    token: str  # nur einmalig bei Erstellung


class AuditOut(ORM):
    id: uuid.UUID
    tenant_id: uuid.UUID | None
    user_id: uuid.UUID | None
    user_email: str | None = None
    api_token_id: uuid.UUID | None
    action: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    ip: str | None
    details: dict[str, Any]
    created_at: datetime
