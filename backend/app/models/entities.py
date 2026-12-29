import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (Index("uq_users_email_lower", func.lower(email), unique=True),)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("id", "user_id", "family_id", name="uq_refresh_sessions_id_user_family"),
        ForeignKeyConstraint(
            ["replaced_by_session_id", "user_id", "family_id"],
            ["refresh_sessions.id", "refresh_sessions.user_id", "refresh_sessions.family_id"],
            ondelete="SET NULL (replaced_by_session_id)",
            name="fk_refresh_sessions_replaced_by",
        ),
        CheckConstraint(
            "replaced_by_session_id <> id", name="ck_refresh_sessions_not_self_replaced"
        ),
        Index("ix_refresh_sessions_user_id", "user_id"),
        Index("ix_refresh_sessions_family_id", "family_id"),
        Index("ix_refresh_sessions_replaced_by", "replaced_by_session_id"),
    )


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_memberships_org_user"),
        CheckConstraint("role IN ('ADMIN', 'OPERATOR', 'VIEWER')", name="ck_memberships_role"),
        Index("ix_memberships_user_id", "user_id"),
    )


class OperatingSystem(Base):
    __tablename__ = "operating_systems"
    id: Mapped[uuid.UUID] = uuid_pk()
    family: Mapped[str] = mapped_column(String(50), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    edition: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'unspecified'")
    )
    architecture: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint(
            "family", "version", "edition", "architecture", name="uq_operating_system_identity"
        ),
        CheckConstraint(
            "architecture IN ('x86', 'x64', 'arm64', 'other')",
            name="ck_operating_system_architecture",
        ),
    )


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    os_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operating_systems.id", ondelete="RESTRICT"), nullable=False
    )
    hostname: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    ram_mb: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_model: Mapped[str | None] = mapped_column(String(150))
    cpu_cores: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_architecture: Mapped[str] = mapped_column(String(20), nullable=False)
    gpu_model: Mapped[str | None] = mapped_column(String(150))
    storage_total_mb: Mapped[int | None] = mapped_column(Integer)
    storage_available_mb: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        UniqueConstraint("id", "organization_id", name="uq_devices_id_org"),
        CheckConstraint("ram_mb > 0", name="ck_devices_ram_positive"),
        CheckConstraint("cpu_cores > 0", name="ck_devices_cpu_cores_positive"),
        CheckConstraint(
            "cpu_architecture IN ('x86', 'x64', 'arm64', 'other')",
            name="ck_devices_cpu_architecture",
        ),
        # A CHECK passes when its expression is NULL, so unknown storage stays valid.
        CheckConstraint("storage_total_mb > 0", name="ck_devices_storage_total_positive"),
        CheckConstraint(
            "storage_available_mb >= 0", name="ck_devices_storage_available_non_negative"
        ),
        CheckConstraint(
            "storage_available_mb <= storage_total_mb",
            name="ck_devices_storage_available_within_total",
        ),
        Index(
            "uq_devices_org_hostname_active",
            "organization_id",
            func.lower(hostname),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_devices_org_id", "organization_id"),
        Index("ix_devices_os_id", "os_id"),
    )


class SoftwareProduct(Base):
    __tablename__ = "software_products"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    vendor: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        UniqueConstraint("id", "organization_id", name="uq_software_products_id_org"),
        Index(
            "uq_software_products_org_name_lower", "organization_id", func.lower(name), unique=True
        ),
    )


class SoftwareVersion(Base):
    __tablename__ = "software_versions"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_number: Mapped[str] = mapped_column(String(50), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'DRAFT'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "organization_id"],
            ["software_products.id", "software_products.organization_id"],
            ondelete="RESTRICT",
            name="fk_software_versions_product_org",
        ),
        UniqueConstraint("id", "organization_id", name="uq_software_versions_id_org"),
        UniqueConstraint(
            "product_id",
            "version_number",
            "revision",
            name="uq_software_versions_product_version_revision",
        ),
        CheckConstraint("revision > 0", name="ck_software_versions_revision_positive"),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'RETIRED')", name="ck_software_versions_status"
        ),
        Index("ix_software_versions_org_id", "organization_id"),
    )


class VersionRequirement(Base):
    __tablename__ = "version_requirements"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    software_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    component: Mapped[str] = mapped_column(String(30), nullable=False)
    requirement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            ondelete="CASCADE",
            name="fk_version_requirements_version_org",
        ),
        UniqueConstraint("id", "organization_id", name="uq_version_requirements_id_org"),
        UniqueConstraint(
            "software_version_id",
            "component",
            "requirement_type",
            name="uq_version_requirements_version_component_type",
        ),
        CheckConstraint(
            "component IN ('RAM', 'CPU_CORES', 'CPU_ARCHITECTURE', 'GPU', 'STORAGE')",
            name="ck_version_requirements_component",
        ),
        CheckConstraint(
            "requirement_type IN ('MINIMUM', 'RECOMMENDED')", name="ck_version_requirements_type"
        ),
        CheckConstraint(
            "severity IN ('MANDATORY', 'ADVISORY')", name="ck_version_requirements_severity"
        ),
        CheckConstraint(
            "requirement_type <> 'RECOMMENDED' OR severity = 'ADVISORY'",
            name="ck_version_requirements_recommended_advisory",
        ),
        CheckConstraint(
            "jsonb_typeof(expected_value) = 'object'",
            name="ck_version_requirements_expected_object",
        ),
        Index("ix_version_requirements_version", "software_version_id", "organization_id"),
    )


class SupportedOperatingSystem(Base):
    __tablename__ = "supported_operating_systems"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    software_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    operating_system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operating_systems.id", ondelete="RESTRICT"), nullable=False
    )
    support_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'SUPPORTED'")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            ondelete="CASCADE",
            name="fk_supported_os_version_org",
        ),
        UniqueConstraint(
            "software_version_id", "operating_system_id", name="uq_supported_os_version_os"
        ),
        UniqueConstraint("id", "organization_id", name="uq_supported_os_id_org"),
        CheckConstraint(
            "support_status IN ('SUPPORTED', 'UNSUPPORTED', 'LIMITED')",
            name="ck_supported_os_status",
        ),
        Index("ix_supported_os_org_id", "organization_id"),
        Index("ix_supported_os_operating_system_id", "operating_system_id"),
    )


class RequirementEvidence(Base):
    __tablename__ = "requirement_evidence"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_requirement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    supported_operating_system_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048))
    notes: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["version_requirement_id", "organization_id"],
            ["version_requirements.id", "version_requirements.organization_id"],
            ondelete="CASCADE",
            name="fk_evidence_requirement_org",
        ),
        ForeignKeyConstraint(
            ["supported_operating_system_id", "organization_id"],
            ["supported_operating_systems.id", "supported_operating_systems.organization_id"],
            ondelete="CASCADE",
            name="fk_evidence_supported_os_org",
        ),
        CheckConstraint(
            "(version_requirement_id IS NOT NULL AND supported_operating_system_id IS NULL) "
            "OR (version_requirement_id IS NULL AND supported_operating_system_id IS NOT NULL)",
            name="ck_evidence_exactly_one_target",
        ),
        Index("ix_requirement_evidence_org_id", "organization_id"),
        Index("ix_requirement_evidence_requirement", "version_requirement_id"),
        Index("ix_requirement_evidence_supported_os", "supported_operating_system_id"),
    )


class CompatibilityCheck(Base):
    __tablename__ = "compatibility_checks"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    software_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    overall_status: Mapped[str] = mapped_column(String(30), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(30), nullable=False)
    device_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    requirements_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["device_id", "organization_id"],
            ["devices.id", "devices.organization_id"],
            ondelete="RESTRICT",
            name="fk_checks_device_org",
        ),
        ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            ondelete="RESTRICT",
            name="fk_checks_software_version_org",
        ),
        UniqueConstraint("id", "organization_id", name="uq_compatibility_checks_id_org"),
        CheckConstraint(
            "overall_status IN ('COMPATIBLE', 'INCOMPATIBLE', "
            "'CONDITIONALLY_COMPATIBLE', 'INDETERMINATE')",
            name="ck_compatibility_checks_status",
        ),
        CheckConstraint(
            "jsonb_typeof(device_snapshot) = 'object'", name="ck_checks_device_snapshot_object"
        ),
        CheckConstraint(
            "jsonb_typeof(requirements_snapshot) = 'object'",
            name="ck_checks_requirements_snapshot_object",
        ),
        Index("ix_compatibility_checks_org_evaluated", "organization_id", "evaluated_at"),
        Index("ix_compatibility_checks_device", "device_id", "evaluated_at"),
        Index("ix_compatibility_checks_version", "software_version_id", "evaluated_at"),
    )


class CompatibilityCheckItem(Base):
    __tablename__ = "compatibility_check_items"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    compatibility_check_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    component: Mapped[str] = mapped_column(String(30), nullable=False)
    requirement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    actual_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["compatibility_check_id", "organization_id"],
            ["compatibility_checks.id", "compatibility_checks.organization_id"],
            ondelete="RESTRICT",
            name="fk_check_items_check_org",
        ),
        CheckConstraint(
            "result IN ('PASS', 'FAIL', 'WARNING', 'UNKNOWN', 'NOT_APPLICABLE')",
            name="ck_check_items_result",
        ),
        CheckConstraint(
            "requirement_type IN ('MINIMUM', 'RECOMMENDED', 'OS_SUPPORT')",
            name="ck_check_items_requirement_type",
        ),
        CheckConstraint(
            "component IN ('RAM', 'CPU_CORES', 'CPU_ARCHITECTURE', 'GPU', 'STORAGE', "
            "'OPERATING_SYSTEM')",
            name="ck_check_items_component",
        ),
        CheckConstraint(
            "(component = 'OPERATING_SYSTEM') = (requirement_type = 'OS_SUPPORT')",
            name="ck_check_items_os_pairing",
        ),
        CheckConstraint(
            "actual_value IS NOT NULL OR result IN ('UNKNOWN', 'NOT_APPLICABLE')",
            name="ck_check_items_actual_value_required",
        ),
        CheckConstraint(
            "jsonb_typeof(expected_value) = 'object' AND jsonb_typeof(actual_value) = 'object'",
            name="ck_check_items_values_object",
        ),
        Index("ix_check_items_check", "compatibility_check_id"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    __table_args__ = (
        Index("ix_audit_logs_org_created", "organization_id", "created_at"),
        Index("ix_audit_logs_entity", "organization_id", "entity_type", "entity_id"),
        Index("ix_audit_logs_actor", "actor_user_id"),
    )
