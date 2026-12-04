"""Wertelisten. In der DB als VARCHAR gespeichert, validiert über die Pydantic-Schemas.

Neue Werte können so ohne DB-Migration ergänzt werden.
"""

from enum import StrEnum


class TenantStatus(StrEnum):
    active = "active"
    inactive = "inactive"


class RoleCode(StrEnum):
    tenant_admin = "tenant_admin"
    app_manager = "app_manager"
    read_only = "read_only"


class AppStatus(StrEnum):
    in_preparation = "in_preparation"
    released = "released"
    deprecated = "deprecated"
    retired = "retired"


class Platform(StrEnum):
    windows = "windows"
    macos = "macos"
    linux = "linux"
    multi = "multi"


class Architecture(StrEnum):
    x86 = "x86"
    x64 = "x64"
    arm64 = "arm64"
    neutral = "neutral"
    multi = "multi"


class VersionStatus(StrEnum):
    planned = "planned"
    in_packaging = "in_packaging"
    testing = "testing"
    released = "released"
    deprecated = "deprecated"
    retired = "retired"


class InstallerType(StrEnum):
    msi = "msi"
    exe = "exe"
    msix = "msix"
    appx = "appx"
    script = "script"
    other = "other"


class RebootBehavior(StrEnum):
    none = "none"
    may_require = "may_require"
    requires = "requires"
    forces = "forces"
    suppressed = "suppressed"


class ExitCodeType(StrEnum):
    success = "success"
    soft_reboot = "soft_reboot"
    hard_reboot = "hard_reboot"
    retry = "retry"
    failure = "failure"


class PackagingMethod(StrEnum):
    psadt = "psadt"
    native_msi = "native_msi"
    msix = "msix"
    script = "script"
    repackaged = "repackaged"
    other = "other"


class DetectionMethod(StrEnum):
    msi_product_code = "msi_product_code"
    registry = "registry"
    file = "file"
    script = "script"


class MecmDeploymentType(StrEnum):
    msi = "msi"
    script = "script"
    msix = "msix"


class MecmInstallBehavior(StrEnum):
    system = "system"
    user = "user"
    system_if_no_user = "system_if_no_user"


class MecmLogonRequirement(StrEnum):
    only_logged_on = "only_logged_on"
    whether_or_not = "whether_or_not"
    only_not_logged_on = "only_not_logged_on"


class MecmUserInteraction(StrEnum):
    hidden = "hidden"
    normal = "normal"
    minimized = "minimized"
    maximized = "maximized"


class InstallContext(StrEnum):
    system = "system"
    user = "user"


class IntuneRestartBehavior(StrEnum):
    based_on_return_code = "based_on_return_code"
    allow = "allow"
    suppress = "suppress"
    force = "force"


class DependencyType(StrEnum):
    requires = "requires"
    optional = "optional"


class DocumentKind(StrEnum):
    preparation = "preparation"
    prerequisites = "prerequisites"
    installation = "installation"
    configuration = "configuration"
    post_installation = "post_installation"
    validation = "validation"
    general = "general"


GUIDE_KINDS = [k for k in DocumentKind if k != DocumentKind.general]


class IssueStatus(StrEnum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    workaround = "workaround"
    not_reproducible = "not_reproducible"


OPEN_ISSUE_STATUSES = [IssueStatus.open, IssueStatus.in_progress]


class SourceType(StrEnum):
    vendor_download = "vendor_download"
    internal_https = "internal_https"
    smb = "smb"
    sharepoint = "sharepoint"
    onedrive = "onedrive"
    azure_blob = "azure_blob"
    other_url = "other_url"


class SourcePurpose(StrEnum):
    vendor_original = "vendor_original"
    internal_download = "internal_download"
    packaging_store = "packaging_store"
    production_store = "production_store"
    archive = "archive"
    other = "other"


class ContentKind(StrEnum):
    original = "original"
    package = "package"


class Availability(StrEnum):
    available = "available"
    unavailable = "unavailable"
    unknown = "unknown"


class ChangeAction(StrEnum):
    create = "create"
    update = "update"
    delete = "delete"


# Sichtbar für Read Only ("freigegeben")
READ_ONLY_APP_STATUSES = [AppStatus.released, AppStatus.deprecated]
READ_ONLY_VERSION_STATUSES = [VersionStatus.released, VersionStatus.deprecated]
