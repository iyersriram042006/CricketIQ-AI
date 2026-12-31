"""Fail-closed validation for databases that synthetic tests may recreate."""

from urllib.parse import urlsplit, urlunsplit


DESIGNATED_TEST_DATABASE = "cricketiq_phase3_test"

# These auxiliary databases are used by specific migration and edge-case tests.
# Never infer disposability from a suffix: cricketiq_rehearsal_test is preserved.
DISPOSABLE_FIXTURE_DATABASES = frozenset({
    DESIGNATED_TEST_DATABASE,
    "cricketiq_bowling_edge_test",
    "cricketiq_indexes_test",
    "cricketiq_integrity_test",
    "cricketiq_migration_test",
    "cricketiq_phase3_007_test",
    "cricketiq_phase3_gduck_test",
    "cricketiq_phase3_mig_test",
    "cricketiq_phase3_pipe_test",
    "cricketiq_real_test",
    "cricketiq_stats_integrity_test",
    "cricketiq_wicket_test",
})


def validate_disposable_url(raw_url: str | None, allowed_databases: frozenset[str]):
    """Return parsed local PostgreSQL URL, or fail without echoing credentials."""
    if not raw_url:
        raise ValueError(
            "Set TEST_DATABASE_URL to the designated local disposable database "
            f"{DESIGNATED_TEST_DATABASE}."
        )
    try:
        parts = urlsplit(raw_url)
        host = parts.hostname
        port = parts.port
        user = parts.username
    except ValueError as exc:
        raise ValueError("Malformed TEST_DATABASE_URL; use a local PostgreSQL URL with an explicit port.") from exc
    if (
        parts.scheme != "postgresql"
        or host not in {"localhost", "127.0.0.1"}
        or port is None
        or port < 1
        or not user
        or parts.query
        or parts.fragment
        or not parts.path.startswith("/")
        or parts.path.count("/") != 1
    ):
        raise ValueError(
            "TEST_DATABASE_URL must be a local postgresql://user@localhost:port/database "
            "URL without query parameters or fragments."
        )
    if parts.path[1:] not in allowed_databases:
        raise ValueError(
            "TEST_DATABASE_URL names an unauthorized database; use the designated "
            f"disposable database {DESIGNATED_TEST_DATABASE}."
        )
    return parts


def url_for_database(parts, database_name: str) -> str:
    """Replace only the parsed database path, never userinfo or hostname text."""
    return urlunsplit((parts.scheme, parts.netloc, f"/{database_name}", "", ""))
