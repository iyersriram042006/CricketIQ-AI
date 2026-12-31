"""Safety checks must reject bad targets before any database connection."""

from unittest.mock import MagicMock

import pytest

from conftest import recreate, drop_disposable_database
from db_safety import (
    DESIGNATED_TEST_DATABASE,
    DISPOSABLE_FIXTURE_DATABASES,
    url_for_database,
    validate_disposable_url,
)


LOCAL_URL = "postgresql://sriram@localhost:5432/cricketiq_phase3_test"


def test_designated_local_database_is_authorized():
    parts = validate_disposable_url(LOCAL_URL, frozenset({DESIGNATED_TEST_DATABASE}))
    assert parts.hostname == "localhost"
    assert parts.port == 5432
    assert parts.path == "/cricketiq_phase3_test"
    fixture_url = url_for_database(parts, "cricketiq_phase3_mig_test")
    assert validate_disposable_url(fixture_url, DISPOSABLE_FIXTURE_DATABASES).path == (
        "/cricketiq_phase3_mig_test"
    )


@pytest.mark.parametrize("raw_url", [
    None,
    "",
    "not-a-url",
    "postgresql://sriram@localhost:bad/cricketiq_phase3_test",
    "postgresql://sriram@localhost:5432/",
    "postgresql://sriram@localhost:5432/cricketiq_rehearsal_test",
    "postgresql://sriram@localhost:5432/cricketiq_phase3_acceptance",
    "postgresql://sriram@localhost:5432/cricketiq_phase3_clone",
    "postgresql://sriram@localhost:5432/arbitrary_test",
    "postgresql://sriram@db.example.com:5432/cricketiq_phase3_test",
    "postgresql://sriram@localhost:5432/cricketiq_phase3_test?dbname=cricketiq_rehearsal_test",
])
def test_rejected_urls_never_connect(raw_url, monkeypatch):
    def forbidden_connect(*_args, **_kwargs):
        raise AssertionError("A rejected target attempted a database connection")

    monkeypatch.setattr("psycopg2.connect", forbidden_connect)
    with pytest.raises(ValueError, match="TEST_DATABASE_URL"):
        validate_disposable_url(raw_url, frozenset({DESIGNATED_TEST_DATABASE}))


@pytest.mark.parametrize("name", [
    "cricketiq_rehearsal_test",
    "cricketiq_phase3_acceptance",
    "cricketiq_phase3_clone",
    "arbitrary_test",
    "cricketiq_phase3_mig_test/../cricketiq_rehearsal_test",
])
def test_rejected_drop_create_targets_never_connect(name, monkeypatch):
    def forbidden_connect(*_args, **_kwargs):
        raise AssertionError("A rejected target attempted a database connection")

    monkeypatch.setattr("psycopg2.connect", forbidden_connect)
    with pytest.raises(pytest.UsageError, match="unauthorized database|local postgresql"):
        recreate(name)
    with pytest.raises(pytest.UsageError, match="unauthorized database|local postgresql"):
        drop_disposable_database(name)


def test_authorized_recreate_uses_validated_admin_url(monkeypatch):
    admin = MagicMock()
    monkeypatch.setattr("psycopg2.connect", MagicMock(return_value=admin))

    target_url = recreate(DESIGNATED_TEST_DATABASE)

    assert target_url.endswith("/cricketiq_phase3_test")
    assert admin.cursor.return_value.__enter__.return_value.execute.call_count == 2
    assert admin.close.call_count == 1


def test_error_does_not_echo_password():
    secret = "do-not-print-this"
    raw_url = f"postgresql://sriram:{secret}@localhost:5432/cricketiq_rehearsal_test"
    with pytest.raises(ValueError) as exc:
        validate_disposable_url(raw_url, frozenset({DESIGNATED_TEST_DATABASE}))
    assert secret not in str(exc.value)
