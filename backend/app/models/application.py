"""Applikationen, Versionen und alle versionsbezogenen Fachdaten.

Mandantenintegrität auf DB-Ebene: Kind-Tabellen referenzieren ihre Eltern über
zusammengesetzte Fremdschlüssel (id, tenant_id). Eine Version kann dadurch selbst bei
einem Programmierfehler nie an eine Applikation eines anderen Mandanten gehängt werden.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantScoped, Timestamps, UUIDPk, utcnow


def _fk_app(ondelete: str = "CASCADE") -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["application_id", "tenant_id"],
        ["applications.id", "applications.tenant_id"],
        ondelete=ondelete,
    )


def _fk_version(ondelete: str = "CASCADE") -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["version_id", "tenant_id"],
        ["application_versions.id", "application_versions.tenant_id"],
        ondelete=ondelete,
    )


class Application(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("tenant_id", "vendor", "name"),
    )

    name: Mapped[str] = mapped_column(String(200))
    vendor: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    technical_contact: Mapped[str | None] = mapped_column(String(200))
    business_contact: Mapped[str | None] = mapped_column(String(200))
    vendor_website: Mapped[str | None] = mapped_column(String(1000))
    download_website: Mapped[str | None] = mapped_column(String(1000))
    internal_download_path: Mapped[str | None] = mapped_column(String(1000))
    repository_link: Mapped[str | None] = mapped_column(String(1000))
    support_url: Mapped[str | None] = mapped_column(String(1000))
    license_info: Mapped[str | None] = mapped_column(Text)
    platform: Mapped[str] = mapped_column(String(20), default="windows")
    architecture: Mapped[str] = mapped_column(String(20), default="x64")
    status: Mapped[str] = mapped_column(String(30), default="in_preparation", index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    tags: Mapped[list["ApplicationTag"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ApplicationTag.name",
        overlaps="tenant_id",
    )
    versions: Mapped[list["ApplicationVersion"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", passive_deletes=True,
        overlaps="tenant_id",
    )


class ApplicationTag(UUIDPk, TenantScoped, Base):
    __tablename__ = "application_tags"
    __table_args__ = (_fk_app(), UniqueConstraint("application_id", "name"))

    application_id: Mapped[uuid.UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(50), index=True)


class ApplicationVersion(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "application_versions"
    __table_args__ = (
        _fk_app(),
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("application_id", "version"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(index=True)

    # Versionsinformationen
    version: Mapped[str] = mapped_column(String(100))
    vendor_build: Mapped[str | None] = mapped_column(String(100))
    release_date: Mapped[date | None] = mapped_column(Date)
    packaging_date: Mapped[date | None] = mapped_column(Date)
    end_of_support_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="planned", index=True)
    change_description: Mapped[str | None] = mapped_column(Text)
    packager_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    # Installationsinformationen (strukturiert, für Automatisierung)
    installer_file_name: Mapped[str | None] = mapped_column(String(500))
    installer_type: Mapped[str] = mapped_column(String(20), default="msi")
    install_command: Mapped[str | None] = mapped_column(Text)
    install_parameters: Mapped[str | None] = mapped_column(Text)
    silent_install_parameters: Mapped[str | None] = mapped_column(Text)
    uninstall_command: Mapped[str | None] = mapped_column(Text)
    uninstall_parameters: Mapped[str | None] = mapped_column(Text)
    repair_command: Mapped[str | None] = mapped_column(Text)
    repair_parameters: Mapped[str | None] = mapped_column(Text)
    reboot_behavior: Mapped[str] = mapped_column(String(30), default="none")
    exit_codes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")

    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    application: Mapped[Application] = relationship(back_populates="versions", overlaps="tenant_id")
    packaging: Mapped["VersionPackaging | None"] = relationship(
        back_populates="version", cascade="all, delete-orphan", uselist=False,
        passive_deletes=True, overlaps="tenant_id",
    )


class VersionPackaging(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "version_packaging"
    __table_args__ = (_fk_version(), UniqueConstraint("version_id"))

    version_id: Mapped[uuid.UUID] = mapped_column()

    packaging_method: Mapped[str | None] = mapped_column(String(30))
    packaging_tools: Mapped[str | None] = mapped_column(Text)
    psadt_version: Mapped[str | None] = mapped_column(String(50))
    install_script: Mapped[str | None] = mapped_column(Text)
    uninstall_script: Mapped[str | None] = mapped_column(Text)
    package_install_command: Mapped[str | None] = mapped_column(Text)
    package_uninstall_command: Mapped[str | None] = mapped_column(Text)

    detection_method: Mapped[str | None] = mapped_column(String(30))
    detection_rules: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    requirements: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")

    mecm_deployment_type: Mapped[str | None] = mapped_column(String(30))
    mecm_install_behavior: Mapped[str | None] = mapped_column(String(30))
    mecm_logon_requirement: Mapped[str | None] = mapped_column(String(30))
    mecm_user_interaction: Mapped[str | None] = mapped_column(String(30))
    mecm_max_runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    mecm_estimated_runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    mecm_notes: Mapped[str | None] = mapped_column(Text)

    intune_install_context: Mapped[str | None] = mapped_column(String(20))
    intune_restart_behavior: Mapped[str | None] = mapped_column(String(30))
    intune_assignment_profiles: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    intune_notes: Mapped[str | None] = mapped_column(Text)

    version: Mapped[ApplicationVersion] = relationship(back_populates="packaging", overlaps="tenant_id")


class ApplicationDependency(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "application_dependencies"
    __table_args__ = (
        _fk_version(),
        ForeignKeyConstraint(
            ["depends_on_application_id", "tenant_id"],
            ["applications.id", "applications.tenant_id"],
            ondelete="CASCADE",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(index=True)
    depends_on_application_id: Mapped[uuid.UUID | None] = mapped_column()
    external_name: Mapped[str | None] = mapped_column(String(200))
    min_version: Mapped[str | None] = mapped_column(String(100))
    dependency_type: Mapped[str] = mapped_column(String(20), default="requires")
    auto_install: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)


class ApplicationDocument(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "application_documents"
    __table_args__ = (
        _fk_app(),
        _fk_version(),
        # Jede Anleitungs-Sektion (kind != general) gibt es pro Version nur einmal.
        Index(
            "uq_application_documents_guide_section",
            "version_id",
            "kind",
            unique=True,
            postgresql_where="kind <> 'general'",
        ),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(30), default="general")
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ApplicationIssue(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "application_issues"
    __table_args__ = (_fk_app(), _fk_version(ondelete="SET NULL (version_id)"))

    application_id: Mapped[uuid.UUID] = mapped_column(index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    is_cross_version: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    symptom: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    cause: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text)
    workaround: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    reported_on: Mapped[date | None] = mapped_column(Date)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class ApplicationSource(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "application_sources"
    __table_args__ = (_fk_version(),)

    version_id: Mapped[uuid.UUID] = mapped_column(index=True)
    label: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(30))
    location: Mapped[str] = mapped_column(String(2000))
    purpose: Mapped[str] = mapped_column(String(30), default="other")
    content_kind: Mapped[str] = mapped_column(String(20), default="original")
    description: Mapped[str | None] = mapped_column(Text)
    access_notes: Mapped[str | None] = mapped_column(Text)
    availability: Mapped[str] = mapped_column(String(20), default="unknown")
    sha256: Mapped[str | None] = mapped_column(String(64))
    last_verified_at: Mapped[date | None] = mapped_column(Date)


class ApplicationChangeLog(UUIDPk, TenantScoped, Base):
    __tablename__ = "application_change_log"
    __table_args__ = (
        _fk_app(),
        ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["application_versions.id", "application_versions.tenant_id"],
            ondelete="SET NULL (version_id)",
        ),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID]
    action: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str | None] = mapped_column(String(300))
    changes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    api_token_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("api_tokens.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
