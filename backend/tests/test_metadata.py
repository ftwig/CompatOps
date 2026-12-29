"""Runs without a database."""

from app.db.base import Base
from app.models import __all__ as model_names

EXPECTED_TABLES = {
    "users",
    "refresh_sessions",
    "organizations",
    "memberships",
    "operating_systems",
    "devices",
    "software_products",
    "software_versions",
    "version_requirements",
    "supported_operating_systems",
    "requirement_evidence",
    "compatibility_checks",
    "compatibility_check_items",
    "audit_logs",
}


def test_all_tables_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    assert len(model_names) == 14
