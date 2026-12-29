"""Runs without a database."""

from tests.db_guard import unsafe_test_database_reason as reason

LOCAL = "postgresql+psycopg://u:p@localhost:5432"


def test_local_test_database_is_allowed() -> None:
    assert reason(f"{LOCAL}/compatops_test", f"{LOCAL}/compatops") is None


def test_unsafe_targets_are_refused() -> None:
    assert reason(f"{LOCAL}/compatops")
    assert reason(f"{LOCAL}/compatops_test?dbname=compatops")
    assert reason(f"{LOCAL}/compatops_test?host=prod.example.com")
    assert reason("postgresql://u:p@prod.example.com/compatops_test")
    assert reason("sqlite:///compatops_test")


def test_application_database_is_refused_even_with_test_suffix() -> None:
    assert reason(f"{LOCAL}/shared_test", "postgresql://x:y@127.0.0.1/shared_test")


def test_remote_needs_explicit_permission() -> None:
    url = "postgresql://u:p@ci-postgres:5432/compatops_test"
    assert reason(url)
    assert reason(url, allow_remote=True) is None
