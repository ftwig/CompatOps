import uuid

import pytest
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from alembic import command


def test_models_match_migrated_schema(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises if autogenerate would produce changes


def test_downgrade_and_upgrade_round_trip(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")
    assert len(inspect(engine).get_table_names()) == 15


def test_offline_sql_generation(database_url: str, alembic_config: Config, capsys) -> None:
    command.upgrade(alembic_config, "head", sql=True)
    sql = capsys.readouterr().out
    assert sql.count("CREATE TABLE") == 15
    assert "lower(hostname)) WHERE deleted_at IS NULL" in sql


def test_upgrade_from_0001_keeps_devices_and_refuses_conflicting_rows(
    engine: Engine, alembic_config: Config
) -> None:
    ids = {name: uuid.uuid4() for name in ("org", "os", "device", "product", "version", "req")}
    statements = (
        "INSERT INTO organizations (id, name) VALUES (:org, 'Org')",
        "INSERT INTO operating_systems (id, family, version, architecture) "
        "VALUES (:os, 'linux', '1', 'x64')",
        "INSERT INTO devices (id, organization_id, os_id, hostname, ram_mb, cpu_cores, "
        "cpu_architecture) VALUES (:device, :org, :os, 'old', 1024, 2, 'x64')",
        "INSERT INTO software_products (id, organization_id, name, vendor) "
        "VALUES (:product, :org, 'P', 'V')",
        "INSERT INTO software_versions (id, organization_id, product_id, version_number) "
        "VALUES (:version, :org, :product, '1')",
        # Valid under 0001 (severity defaults to MANDATORY), contradictory under 0002.
        "INSERT INTO version_requirements (id, organization_id, software_version_id, component, "
        "requirement_type, expected_value) "
        "VALUES (:req, :org, :version, 'RAM', 'RECOMMENDED', '{\"mb\": 1}')",
    )
    try:
        command.downgrade(alembic_config, "base")
        command.upgrade(alembic_config, "0001")
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement), ids)
        with pytest.raises(RuntimeError, match="Cannot apply 0002"):
            command.upgrade(alembic_config, "head")
        with engine.begin() as connection:
            connection.execute(text("UPDATE version_requirements SET severity = 'ADVISORY'"))
        command.upgrade(alembic_config, "head")
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT storage_total_mb, storage_available_mb FROM devices")
            ).one()
        assert tuple(row) == (None, None)
    finally:
        command.downgrade(alembic_config, "base")
        command.upgrade(alembic_config, "head")
