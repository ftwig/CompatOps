"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-28 18:47:15.687448
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "operating_systems",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("family", sa.String(length=50), nullable=False),
        sa.Column("version", sa.String(length=50), nullable=False),
        sa.Column(
            "edition", sa.String(length=50), server_default=sa.text("'unspecified'"), nullable=False
        ),
        sa.Column("architecture", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "architecture IN ('x86', 'x64', 'arm64', 'other')",
            name="ck_operating_system_architecture",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operating_systems")),
        sa.UniqueConstraint(
            "family", "version", "edition", "architecture", name="uq_operating_system_identity"
        ),
    )
    op.create_table(
        "organizations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column(
            "old_values", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "new_values", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_user_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_audit_logs_organization_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_logs_actor", "audit_logs", ["actor_user_id"], unique=False)
    op.create_index(
        "ix_audit_logs_entity",
        "audit_logs",
        ["organization_id", "entity_type", "entity_id"],
        unique=False,
    )
    op.create_index(
        "ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at"], unique=False
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("os_id", sa.UUID(), nullable=False),
        sa.Column("hostname", sa.String(length=120), nullable=False),
        sa.Column("manufacturer", sa.String(length=100), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("ram_mb", sa.Integer(), nullable=False),
        sa.Column("cpu_model", sa.String(length=150), nullable=True),
        sa.Column("cpu_cores", sa.Integer(), nullable=False),
        sa.Column("cpu_architecture", sa.String(length=20), nullable=False),
        sa.Column("gpu_model", sa.String(length=150), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cpu_architecture IN ('x86', 'x64', 'arm64', 'other')",
            name="ck_devices_cpu_architecture",
        ),
        sa.CheckConstraint("cpu_cores > 0", name="ck_devices_cpu_cores_positive"),
        sa.CheckConstraint("ram_mb > 0", name="ck_devices_ram_positive"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_devices_organization_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["os_id"], ["operating_systems.id"], name=op.f("fk_devices_os_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_devices")),
        sa.UniqueConstraint("id", "organization_id", name="uq_devices_id_org"),
    )
    op.create_index("ix_devices_org_id", "devices", ["organization_id"], unique=False)
    op.create_index("ix_devices_os_id", "devices", ["os_id"], unique=False)
    op.create_index(
        "uq_devices_org_hostname_active",
        "devices",
        ["organization_id", sa.literal_column("lower(hostname)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "memberships",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('ADMIN', 'OPERATOR', 'VIEWER')", name="ck_memberships_role"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_memberships_organization_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_memberships_user_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memberships")),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_memberships_org_user"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"], unique=False)
    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_session_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "replaced_by_session_id <> id", name="ck_refresh_sessions_not_self_replaced"
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_session_id", "user_id", "family_id"],
            ["refresh_sessions.id", "refresh_sessions.user_id", "refresh_sessions.family_id"],
            name="fk_refresh_sessions_replaced_by",
            ondelete="SET NULL (replaced_by_session_id)",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_refresh_sessions_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_sessions")),
        sa.UniqueConstraint(
            "id", "user_id", "family_id", name="uq_refresh_sessions_id_user_family"
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_sessions_token_hash")),
    )
    op.create_index(
        "ix_refresh_sessions_family_id", "refresh_sessions", ["family_id"], unique=False
    )
    op.create_index(
        "ix_refresh_sessions_replaced_by",
        "refresh_sessions",
        ["replaced_by_session_id"],
        unique=False,
    )
    op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"], unique=False)
    op.create_table(
        "software_products",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("vendor", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_software_products_organization_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_software_products")),
        sa.UniqueConstraint("id", "organization_id", name="uq_software_products_id_org"),
    )
    op.create_index(
        "uq_software_products_org_name_lower",
        "software_products",
        ["organization_id", sa.literal_column("lower(name)")],
        unique=True,
    )
    op.create_table(
        "software_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.String(length=50), nullable=False),
        sa.Column("revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'RETIRED')", name="ck_software_versions_status"
        ),
        sa.CheckConstraint("revision > 0", name="ck_software_versions_revision_positive"),
        sa.ForeignKeyConstraint(
            ["product_id", "organization_id"],
            ["software_products.id", "software_products.organization_id"],
            name="fk_software_versions_product_org",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_software_versions")),
        sa.UniqueConstraint("id", "organization_id", name="uq_software_versions_id_org"),
        sa.UniqueConstraint(
            "product_id",
            "version_number",
            "revision",
            name="uq_software_versions_product_version_revision",
        ),
    )
    op.create_index(
        "ix_software_versions_org_id", "software_versions", ["organization_id"], unique=False
    )
    op.create_table(
        "compatibility_checks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=False),
        sa.Column("software_version_id", sa.UUID(), nullable=False),
        sa.Column(
            "evaluated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("overall_status", sa.String(length=30), nullable=False),
        sa.Column("engine_version", sa.String(length=30), nullable=False),
        sa.Column("device_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requirements_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(device_snapshot) = 'object'", name="ck_checks_device_snapshot_object"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(requirements_snapshot) = 'object'",
            name="ck_checks_requirements_snapshot_object",
        ),
        sa.CheckConstraint(
            "overall_status IN ('COMPATIBLE', 'INCOMPATIBLE', "
            "'CONDITIONALLY_COMPATIBLE', 'INDETERMINATE')",
            name="ck_compatibility_checks_status",
        ),
        sa.ForeignKeyConstraint(
            ["device_id", "organization_id"],
            ["devices.id", "devices.organization_id"],
            name="fk_checks_device_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            name="fk_checks_software_version_org",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_compatibility_checks")),
        sa.UniqueConstraint("id", "organization_id", name="uq_compatibility_checks_id_org"),
    )
    op.create_index(
        "ix_compatibility_checks_device",
        "compatibility_checks",
        ["device_id", "evaluated_at"],
        unique=False,
    )
    op.create_index(
        "ix_compatibility_checks_org_evaluated",
        "compatibility_checks",
        ["organization_id", "evaluated_at"],
        unique=False,
    )
    op.create_index(
        "ix_compatibility_checks_version",
        "compatibility_checks",
        ["software_version_id", "evaluated_at"],
        unique=False,
    )
    op.create_table(
        "supported_operating_systems",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("software_version_id", sa.UUID(), nullable=False),
        sa.Column("operating_system_id", sa.UUID(), nullable=False),
        sa.Column(
            "support_status",
            sa.String(length=20),
            server_default=sa.text("'SUPPORTED'"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "support_status IN ('SUPPORTED', 'UNSUPPORTED', 'LIMITED')",
            name="ck_supported_os_status",
        ),
        sa.ForeignKeyConstraint(
            ["operating_system_id"],
            ["operating_systems.id"],
            name=op.f("fk_supported_operating_systems_operating_system_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            name="fk_supported_os_version_org",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supported_operating_systems")),
        sa.UniqueConstraint("id", "organization_id", name="uq_supported_os_id_org"),
        sa.UniqueConstraint(
            "software_version_id", "operating_system_id", name="uq_supported_os_version_os"
        ),
    )
    op.create_index(
        "ix_supported_os_operating_system_id",
        "supported_operating_systems",
        ["operating_system_id"],
        unique=False,
    )
    op.create_index(
        "ix_supported_os_org_id", "supported_operating_systems", ["organization_id"], unique=False
    )
    op.create_table(
        "version_requirements",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("software_version_id", sa.UUID(), nullable=False),
        sa.Column("component", sa.String(length=30), nullable=False),
        sa.Column("requirement_type", sa.String(length=20), nullable=False),
        sa.Column("expected_value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "severity", sa.String(length=20), server_default=sa.text("'MANDATORY'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "component IN ('RAM', 'CPU_CORES', 'CPU_ARCHITECTURE', 'GPU', 'STORAGE')",
            name="ck_version_requirements_component",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(expected_value) = 'object'",
            name="ck_version_requirements_expected_object",
        ),
        sa.CheckConstraint(
            "requirement_type IN ('MINIMUM', 'RECOMMENDED')", name="ck_version_requirements_type"
        ),
        sa.CheckConstraint(
            "severity IN ('MANDATORY', 'ADVISORY')", name="ck_version_requirements_severity"
        ),
        sa.ForeignKeyConstraint(
            ["software_version_id", "organization_id"],
            ["software_versions.id", "software_versions.organization_id"],
            name="fk_version_requirements_version_org",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_version_requirements")),
        sa.UniqueConstraint("id", "organization_id", name="uq_version_requirements_id_org"),
    )
    op.create_index(
        "ix_version_requirements_version",
        "version_requirements",
        ["software_version_id", "organization_id"],
        unique=False,
    )
    op.create_table(
        "compatibility_check_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("compatibility_check_id", sa.UUID(), nullable=False),
        sa.Column("component", sa.String(length=30), nullable=False),
        sa.Column("requirement_type", sa.String(length=20), nullable=False),
        sa.Column("expected_value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "actual_value",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "(component = 'OPERATING_SYSTEM') = (requirement_type = 'OS_SUPPORT')",
            name="ck_check_items_os_pairing",
        ),
        sa.CheckConstraint(
            "actual_value IS NOT NULL OR result IN ('UNKNOWN', 'NOT_APPLICABLE')",
            name="ck_check_items_actual_value_required",
        ),
        sa.CheckConstraint(
            "component IN ('RAM', 'CPU_CORES', 'CPU_ARCHITECTURE', 'GPU', 'STORAGE', "
            "'OPERATING_SYSTEM')",
            name="ck_check_items_component",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(expected_value) = 'object' AND jsonb_typeof(actual_value) = 'object'",
            name="ck_check_items_values_object",
        ),
        sa.CheckConstraint(
            "requirement_type IN ('MINIMUM', 'RECOMMENDED', 'OS_SUPPORT')",
            name="ck_check_items_requirement_type",
        ),
        sa.CheckConstraint(
            "result IN ('PASS', 'FAIL', 'WARNING', 'UNKNOWN', 'NOT_APPLICABLE')",
            name="ck_check_items_result",
        ),
        sa.ForeignKeyConstraint(
            ["compatibility_check_id", "organization_id"],
            ["compatibility_checks.id", "compatibility_checks.organization_id"],
            name="fk_check_items_check_org",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_compatibility_check_items")),
    )
    op.create_index(
        "ix_check_items_check",
        "compatibility_check_items",
        ["compatibility_check_id"],
        unique=False,
    )
    op.create_table(
        "requirement_evidence",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("version_requirement_id", sa.UUID(), nullable=True),
        sa.Column("supported_operating_system_id", sa.UUID(), nullable=True),
        sa.Column("source_title", sa.String(length=200), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(version_requirement_id IS NOT NULL AND supported_operating_system_id IS NULL) "
            "OR (version_requirement_id IS NULL AND supported_operating_system_id IS NOT NULL)",
            name="ck_evidence_exactly_one_target",
        ),
        sa.ForeignKeyConstraint(
            ["supported_operating_system_id", "organization_id"],
            ["supported_operating_systems.id", "supported_operating_systems.organization_id"],
            name="fk_evidence_supported_os_org",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_requirement_id", "organization_id"],
            ["version_requirements.id", "version_requirements.organization_id"],
            name="fk_evidence_requirement_org",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requirement_evidence")),
    )
    op.create_index(
        "ix_requirement_evidence_org_id", "requirement_evidence", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_requirement_evidence_requirement",
        "requirement_evidence",
        ["version_requirement_id"],
        unique=False,
    )
    op.create_index(
        "ix_requirement_evidence_supported_os",
        "requirement_evidence",
        ["supported_operating_system_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_requirement_evidence_supported_os", table_name="requirement_evidence")
    op.drop_index("ix_requirement_evidence_requirement", table_name="requirement_evidence")
    op.drop_index("ix_requirement_evidence_org_id", table_name="requirement_evidence")
    op.drop_table("requirement_evidence")
    op.drop_index("ix_check_items_check", table_name="compatibility_check_items")
    op.drop_table("compatibility_check_items")
    op.drop_index("ix_version_requirements_version", table_name="version_requirements")
    op.drop_table("version_requirements")
    op.drop_index("ix_supported_os_org_id", table_name="supported_operating_systems")
    op.drop_index("ix_supported_os_operating_system_id", table_name="supported_operating_systems")
    op.drop_table("supported_operating_systems")
    op.drop_index("ix_compatibility_checks_version", table_name="compatibility_checks")
    op.drop_index("ix_compatibility_checks_org_evaluated", table_name="compatibility_checks")
    op.drop_index("ix_compatibility_checks_device", table_name="compatibility_checks")
    op.drop_table("compatibility_checks")
    op.drop_index("ix_software_versions_org_id", table_name="software_versions")
    op.drop_table("software_versions")
    op.drop_index("uq_software_products_org_name_lower", table_name="software_products")
    op.drop_table("software_products")
    op.drop_index("ix_refresh_sessions_user_id", table_name="refresh_sessions")
    op.drop_index("ix_refresh_sessions_replaced_by", table_name="refresh_sessions")
    op.drop_index("ix_refresh_sessions_family_id", table_name="refresh_sessions")
    op.drop_table("refresh_sessions")
    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_table("memberships")
    op.drop_index(
        "uq_devices_org_hostname_active",
        table_name="devices",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("ix_devices_os_id", table_name="devices")
    op.drop_index("ix_devices_org_id", table_name="devices")
    op.drop_table("devices")
    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
    op.drop_table("organizations")
    op.drop_table("operating_systems")
