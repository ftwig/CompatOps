"""Decides whether a database may be wiped by the test suite. Standard library only."""

from urllib.parse import parse_qs, urlsplit

LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1"}
# libpq query parameters that can silently point the connection somewhere else.
REDIRECTING_PARAMETERS = {"dbname", "host", "hostaddr", "port", "service"}


def _target(url: str) -> tuple[str, int, str]:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return (
        "localhost" if host in LOCAL_HOSTS else host,
        parts.port or 5432,
        parts.path.lstrip("/"),
    )


def unsafe_test_database_reason(
    test_url: str, app_url: str | None = None, *, allow_remote: bool = False
) -> str | None:
    """Return why test_url must not be wiped, or None if it may be."""
    parts = urlsplit(test_url)
    if not parts.scheme.startswith("postgresql"):
        return "TEST_DATABASE_URL must be a PostgreSQL URL"
    if REDIRECTING_PARAMETERS & set(parse_qs(parts.query, keep_blank_values=True)):
        return "TEST_DATABASE_URL must not override the host or database in its query string"
    host, _, database = _target(test_url)
    if not database.endswith("_test"):
        return "TEST_DATABASE_URL must name a database ending in '_test'"
    if host != "localhost" and not allow_remote:
        return "TEST_DATABASE_URL is not local; set ALLOW_REMOTE_TEST_DATABASE=1 to permit it"
    if app_url and _target(app_url) == _target(test_url):
        return "TEST_DATABASE_URL points at the same database as DATABASE_URL"
    return None
