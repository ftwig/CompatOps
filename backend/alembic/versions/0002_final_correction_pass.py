"""final correction pass

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29 00:00:00.000000

Adds device storage columns, requirement consistency rules and drops the severity default.

audit_logs is deliberately unchanged: a composite foreign key to memberships would either block
removing any member who has audit history (RESTRICT) or rewrite or delete that history
(SET NULL / CASCADE). Actor membership is checked when the event is written, in
app/services/audit.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _refuse_conflicting_rows() -> None:
    """Stop with a clear message rather than rewriting requirement data.

    Skipped for offline SQL, where the ADD CONSTRAINT statements fail on such rows anyway.
    """
    if op.get_context().as_sql:
        return
    connection = op.get_bind()
    contradictory = connection.scalar(
        sa.text(
            "SELECT count(*) FROM version_requirements "
            "WHERE requirement_type = 'RECOMMENDED' AND severity <> 'ADVISORY'"
        )
    )
    duplicated = connection.scalar(
        sa.text(
            "SELECT count(*) FROM ("
            "SELECT 1 FROM version_requirements "
            "GROUP BY software_version_id, component, requirement_type "
            "HAVING count(*) > 1) AS duplicates"
        )
    )
    if contradictory or duplicated:
        raise RuntimeError(
            f"Cannot apply 0002: {contradictory} RECOMMENDED requirement(s) are not ADVISORY and "
            f"{duplicated} (version, component, type) group(s) are duplicated. "
            "Resolve these rows, then run the upgrade again. No data was changed."
        )


def upgrade() -> None:
    _refuse_conflicting_rows()

    op.add_column("devices", sa.Column("storage_total_mb", sa.Integer(), nullable=True))
    op.add_column("devices", sa.Column("storage_available_mb", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_devices_storage_total_positive", "devices", "storage_total_mb > 0"
    )
    op.create_check_constraint(
        "ck_devices_storage_available_non_negative", "devices", "storage_available_mb >= 0"
    )
    op.create_check_constraint(
        "ck_devices_storage_available_within_total",
        "devices",
        "storage_available_mb <= storage_total_mb",
    )

    op.alter_column(
        "version_requirements",
        "severity",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        existing_server_default=sa.text("'MANDATORY'"),
        server_default=None,
    )
    op.create_check_constraint(
        "ck_version_requirements_recommended_advisory",
        "version_requirements",
        "requirement_type <> 'RECOMMENDED' OR severity = 'ADVISORY'",
    )
    op.create_unique_constraint(
        "uq_version_requirements_version_component_type",
        "version_requirements",
        ["software_version_id", "component", "requirement_type"],
    )


def downgrade() -> None:
    """Restores the 0001 schema. Recorded storage values are lost."""
    op.drop_constraint(
        "uq_version_requirements_version_component_type", "version_requirements", type_="unique"
    )
    op.drop_constraint(
        "ck_version_requirements_recommended_advisory", "version_requirements", type_="check"
    )
    op.alter_column(
        "version_requirements",
        "severity",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default=sa.text("'MANDATORY'"),
    )
    op.drop_constraint("ck_devices_storage_available_within_total", "devices", type_="check")
    op.drop_constraint("ck_devices_storage_available_non_negative", "devices", type_="check")
    op.drop_constraint("ck_devices_storage_total_positive", "devices", type_="check")
    op.drop_column("devices", "storage_available_mb")
    op.drop_column("devices", "storage_total_mb")
