"""Schemas für Applikationen, Versionen und versionsbezogene Fachdaten."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, field_validator, model_validator

from app.models.enums import (
    AppStatus,
    Architecture,
    Availability,
    ContentKind,
    DependencyType,
    DetectionMethod,
    DocumentKind,
    ExitCodeType,
    InstallContext,
    InstallerType,
    IntuneRestartBehavior,
    IssueStatus,
    MecmDeploymentType,
    MecmInstallBehavior,
    MecmLogonRequirement,
    MecmUserInteraction,
    PackagingMethod,
    Platform,
    RebootBehavior,
    SourcePurpose,
    SourceType,
    VersionStatus,
)
from app.schemas.common import ORM, Input, Name, UserRef
from app.services.validation import (
    OptLocation,
    OptSha256,
    OptStr,
    OptWebUrl,
    assert_no_credentials,
    strip_str,
    validate_location,
)

# Mehrzeiliger Text: Leerraum bleibt erhalten (Skripte!), reiner Leerraum wird zu None.
Text = Annotated[
    str | None, BeforeValidator(lambda v: v if not isinstance(v, str) or v.strip() else None)
]
Tag = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                Field(min_length=1, max_length=50, pattern=r"^[\w .+#-]+$")]

# ======================================================================================
# Applikation
# ======================================================================================


class ApplicationIn(Input):
    name: Name
    vendor: Name
    description: Text = None
    category: OptStr = Field(None, max_length=100)
    owner_user_id: uuid.UUID | None = None
    technical_contact: OptStr = Field(None, max_length=200)
    business_contact: OptStr = Field(None, max_length=200)
    vendor_website: OptWebUrl = None
    download_website: OptWebUrl = None
    internal_download_path: OptLocation = None
    repository_link: OptLocation = None
    support_url: OptWebUrl = None
    license_info: Text = None
    platform: Platform = Platform.windows
    architecture: Architecture = Architecture.x64
    status: AppStatus = AppStatus.in_preparation
    tags: list[Tag] = Field(default_factory=list, max_length=30)

    @field_validator("tags")
    @classmethod
    def _uniq(cls, v: list[str]) -> list[str]:
        return sorted(set(v))


class ApplicationListItem(ORM):
    id: uuid.UUID
    name: str
    vendor: str
    category: str | None
    platform: str
    architecture: str
    status: str
    owner: UserRef | None = None
    tags: list[str] = []
    version_count: int = 0
    latest_version: str | None = None
    open_issue_count: int = 0
    updated_at: datetime


class ApplicationOut(ORM):
    id: uuid.UUID
    name: str
    vendor: str
    description: str | None
    category: str | None
    owner_user_id: uuid.UUID | None
    owner: UserRef | None = None
    technical_contact: str | None
    business_contact: str | None
    vendor_website: str | None
    download_website: str | None
    internal_download_path: str | None
    repository_link: str | None
    support_url: str | None
    license_info: str | None
    platform: str
    architecture: str
    status: str
    tags: list[str] = []
    created_at: datetime
    updated_at: datetime
    created_by_user: UserRef | None = None
    updated_by_user: UserRef | None = None

    @field_validator("tags", mode="before")
    @classmethod
    def _tags(cls, v: Any) -> list[str]:
        return [t if isinstance(t, str) else t.name for t in v or []]


# ======================================================================================
# Version
# ======================================================================================


class ExitCode(Input):
    code: int = Field(ge=-(2**31), le=2**32 - 1)
    type: ExitCodeType
    description: OptStr = Field(None, max_length=300)


class VersionIn(Input):
    version: Annotated[str, BeforeValidator(strip_str), Field(min_length=1, max_length=100)]
    vendor_build: OptStr = Field(None, max_length=100)
    release_date: date | None = None
    packaging_date: date | None = None
    end_of_support_date: date | None = None
    status: VersionStatus = VersionStatus.planned
    change_description: Text = None
    packager_user_id: uuid.UUID | None = None

    installer_file_name: OptStr = Field(None, max_length=500)
    installer_type: InstallerType = InstallerType.msi
    install_command: Text = None
    install_parameters: Text = None
    silent_install_parameters: Text = None
    uninstall_command: Text = None
    uninstall_parameters: Text = None
    repair_command: Text = None
    repair_parameters: Text = None
    reboot_behavior: RebootBehavior = RebootBehavior.none
    exit_codes: list[ExitCode] = Field(default_factory=list, max_length=100)

    @field_validator("exit_codes")
    @classmethod
    def _uniq_codes(cls, v: list[ExitCode]) -> list[ExitCode]:
        codes = [e.code for e in v]
        if len(codes) != len(set(codes)):
            raise ValueError("Exitcodes müssen eindeutig sein.")
        return sorted(v, key=lambda e: e.code)


class VersionCreateIn(VersionIn):
    clone_from_version_id: uuid.UUID | None = Field(
        None, description="Installation, Paketierung, Quellen, Abhängigkeiten und "
        "Installationsanleitung aus einer bestehenden Version übernehmen."
    )


class VersionListItem(ORM):
    id: uuid.UUID
    application_id: uuid.UUID
    application_name: str | None = None
    application_vendor: str | None = None
    version: str
    vendor_build: str | None
    status: str
    installer_type: str
    release_date: date | None
    packaging_date: date | None
    end_of_support_date: date | None
    open_issue_count: int = 0
    updated_at: datetime


class VersionOut(ORM):
    id: uuid.UUID
    application_id: uuid.UUID
    version: str
    vendor_build: str | None
    release_date: date | None
    packaging_date: date | None
    end_of_support_date: date | None
    status: str
    change_description: str | None
    packager_user_id: uuid.UUID | None
    packager: UserRef | None = None
    installer_file_name: str | None
    installer_type: str
    install_command: str | None
    install_parameters: str | None
    silent_install_parameters: str | None
    uninstall_command: str | None
    uninstall_parameters: str | None
    repair_command: str | None
    repair_parameters: str | None
    reboot_behavior: str
    exit_codes: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime


# ======================================================================================
# Paketierung
# ======================================================================================

Operator = Literal["equals", "not_equals", "greater", "greater_equal", "less", "less_equal"]
Hive = Literal["HKLM", "HKCU", "HKCR", "HKU"]


class MsiRule(Input):
    type: Literal["msi"]
    product_code: Annotated[str, Field(pattern=r"^\{[0-9A-Fa-f-]{36}\}$")]
    product_version: OptStr = Field(None, max_length=100)
    operator: Operator | None = None


class RegistryRule(Input):
    type: Literal["registry"]
    hive: Hive = "HKLM"
    key: Annotated[str, Field(min_length=1, max_length=1000)]
    value_name: OptStr = Field(None, max_length=300)
    check: Literal["exists", "string", "version", "integer"] = "exists"
    operator: Operator | None = None
    value: OptStr = Field(None, max_length=500)
    is_64bit: bool = True


class FileRule(Input):
    type: Literal["file"]
    path: Annotated[str, Field(min_length=1, max_length=1000)]
    file_name: Annotated[str, Field(min_length=1, max_length=300)]
    check: Literal["exists", "version", "size", "modified"] = "exists"
    operator: Operator | None = None
    value: OptStr = Field(None, max_length=500)
    is_64bit: bool = True


class ScriptRule(Input):
    type: Literal["script"]
    language: Literal["powershell", "vbscript", "jscript"] = "powershell"
    script: Annotated[str, Field(min_length=1, max_length=100_000)]
    run_as_32bit: bool = False


DetectionRule = Annotated[MsiRule | RegistryRule | FileRule | ScriptRule, Field(discriminator="type")]


class Requirements(Input):
    os_min_version: OptStr = Field(None, max_length=100)
    architectures: list[Literal["x86", "x64", "arm64"]] = Field(default_factory=list)
    min_disk_space_mb: int | None = Field(None, ge=0)
    min_memory_mb: int | None = Field(None, ge=0)
    additional: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=50
    )


class PackagingIn(Input):
    packaging_method: PackagingMethod | None = None
    packaging_tools: Text = None
    psadt_version: OptStr = Field(None, max_length=50)
    install_script: Text = None
    uninstall_script: Text = None
    package_install_command: Text = None
    package_uninstall_command: Text = None

    detection_method: DetectionMethod | None = None
    detection_rules: list[DetectionRule] = Field(default_factory=list, max_length=50)
    requirements: Requirements = Field(default_factory=Requirements)

    mecm_deployment_type: MecmDeploymentType | None = None
    mecm_install_behavior: MecmInstallBehavior | None = None
    mecm_logon_requirement: MecmLogonRequirement | None = None
    mecm_user_interaction: MecmUserInteraction | None = None
    mecm_max_runtime_minutes: int | None = Field(None, ge=15, le=720)
    mecm_estimated_runtime_minutes: int | None = Field(None, ge=0, le=720)
    mecm_notes: Text = None

    intune_install_context: InstallContext | None = None
    intune_restart_behavior: IntuneRestartBehavior | None = None
    intune_assignment_profiles: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=50
    )
    intune_notes: Text = None


class PackagingOut(ORM):
    version_id: uuid.UUID
    packaging_method: str | None = None
    packaging_tools: str | None = None
    psadt_version: str | None = None
    install_script: str | None = None
    uninstall_script: str | None = None
    package_install_command: str | None = None
    package_uninstall_command: str | None = None
    detection_method: str | None = None
    detection_rules: list[dict[str, Any]] = []
    requirements: dict[str, Any] = {}
    mecm_deployment_type: str | None = None
    mecm_install_behavior: str | None = None
    mecm_logon_requirement: str | None = None
    mecm_user_interaction: str | None = None
    mecm_max_runtime_minutes: int | None = None
    mecm_estimated_runtime_minutes: int | None = None
    mecm_notes: str | None = None
    intune_install_context: str | None = None
    intune_restart_behavior: str | None = None
    intune_assignment_profiles: list[str] = []
    intune_notes: str | None = None
    updated_at: datetime | None = None


# ======================================================================================
# Abhängigkeiten
# ======================================================================================


class DependencyIn(Input):
    depends_on_application_id: uuid.UUID | None = None
    external_name: OptStr = Field(None, max_length=200)
    min_version: OptStr = Field(None, max_length=100)
    dependency_type: DependencyType = DependencyType.requires
    auto_install: bool = True
    notes: Text = None

    @model_validator(mode="after")
    def _target(self) -> "DependencyIn":
        if bool(self.depends_on_application_id) == bool(self.external_name):
            raise ValueError("Entweder eine Applikation oder einen externen Namen angeben.")
        return self


class DependencyOut(ORM):
    id: uuid.UUID
    version_id: uuid.UUID
    depends_on_application_id: uuid.UUID | None
    depends_on_application_name: str | None = None
    external_name: str | None
    min_version: str | None
    dependency_type: str
    auto_install: bool
    notes: str | None


# ======================================================================================
# Dokumente
# ======================================================================================


class DocumentIn(Input):
    title: Annotated[str, BeforeValidator(strip_str), Field(min_length=1, max_length=300)]
    content: Annotated[str, Field(max_length=500_000)] = ""
    sort_order: int = 0


class DocumentCreateIn(DocumentIn):
    version_id: uuid.UUID | None = None
    kind: DocumentKind = DocumentKind.general


class GuideSectionIn(Input):
    content: Annotated[str, Field(max_length=500_000)] = ""


class DocumentOut(ORM):
    id: uuid.UUID
    application_id: uuid.UUID
    version_id: uuid.UUID | None
    kind: str
    title: str
    content: str
    sort_order: int
    updated_at: datetime


# ======================================================================================
# Probleme
# ======================================================================================


class IssueIn(Input):
    title: Annotated[str, BeforeValidator(strip_str), Field(min_length=1, max_length=300)]
    version_id: uuid.UUID | None = None
    is_cross_version: bool = False
    description: Text = None
    symptom: Text = None
    error_message: Text = None
    cause: Text = None
    resolution: Text = None
    workaround: Text = None
    status: IssueStatus = IssueStatus.open
    reported_on: date | None = None
    responsible_user_id: uuid.UUID | None = None


class IssueOut(ORM):
    id: uuid.UUID
    application_id: uuid.UUID
    application_name: str | None = None
    version_id: uuid.UUID | None
    version: str | None = None
    is_cross_version: bool
    title: str
    description: str | None
    symptom: str | None
    error_message: str | None
    cause: str | None
    resolution: str | None
    workaround: str | None
    status: str
    reported_on: date | None
    responsible_user_id: uuid.UUID | None
    responsible: UserRef | None = None
    created_at: datetime
    updated_at: datetime


# ======================================================================================
# Quellen
# ======================================================================================


class SourceIn(Input):
    label: Annotated[str, BeforeValidator(strip_str), Field(min_length=1, max_length=200)]
    source_type: SourceType
    location: Annotated[str, BeforeValidator(strip_str), Field(min_length=3, max_length=2000)]
    purpose: SourcePurpose = SourcePurpose.other
    content_kind: ContentKind = ContentKind.original
    description: Text = None
    access_notes: Text = None
    availability: Availability = Availability.unknown
    sha256: OptSha256 = None
    last_verified_at: date | None = None

    @model_validator(mode="after")
    def _location(self) -> "SourceIn":
        loc = self.location
        if self.source_type == SourceType.smb:
            if not (loc.startswith("\\\\") or loc.lower().startswith("smb://")):
                raise ValueError("SMB-Quellen erwarten einen UNC-Pfad (\\\\server\\freigabe) oder smb://")
            validate_location(loc)
        elif self.source_type == SourceType.vendor_download or self.source_type == SourceType.other_url:
            if not loc.lower().startswith(("https://", "http://")):
                raise ValueError("Erwartet eine URL (https://…)")
            assert_no_credentials(loc)
        else:
            if not loc.lower().startswith("https://"):
                raise ValueError("Dieser Quellentyp erwartet eine https://-URL")
            assert_no_credentials(loc)
        return self


class SourceOut(ORM):
    id: uuid.UUID
    version_id: uuid.UUID
    label: str
    source_type: str
    location: str
    purpose: str
    content_kind: str
    description: str | None
    access_notes: str | None
    availability: str
    sha256: str | None
    last_verified_at: date | None
    updated_at: datetime


# ======================================================================================
# Änderungsverlauf
# ======================================================================================


class ChangeLogOut(ORM):
    id: uuid.UUID
    application_id: uuid.UUID
    version_id: uuid.UUID | None
    entity_type: str
    entity_id: uuid.UUID
    action: str
    summary: str | None
    changes: dict[str, Any]
    user: UserRef | None = None
    api_token_id: uuid.UUID | None
    created_at: datetime
