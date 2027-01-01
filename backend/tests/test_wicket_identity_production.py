"""Production opt-in is fail-closed without a real Neon connection."""

import sys
from unittest.mock import MagicMock

import pytest

import backfill_wicket_identity_from_raw as module


HOST = "ep-safe-123.us-east-2.aws.neon.tech"
URL = f"postgresql://neondb_owner:dummy-secret@{HOST}:5432/neondb?sslmode=verify-full"
IDENTITY = ("neondb", "neondb_owner", 5432)
SETTINGS = {"host": HOST, "port": "5432", "dbname": "neondb", "user": "neondb_owner", "sslmode": "verify-full"}


@pytest.fixture(autouse=True)
def clean_libpq_target_environment(monkeypatch):
    for key in module.PRODUCTION_ENV_OVERRIDES:
        monkeypatch.delenv(key, raising=False)


def test_valid_production_configuration_and_local_guard_remains_closed():
    assert module.validate_production_url(URL, HOST) == HOST
    with pytest.raises(ValueError):
        module.validate_target_url(URL)


@pytest.mark.parametrize("url,host", [(None, HOST), (URL, None), (URL, "ep-safe-123-pooler.us-east-2.aws.neon.tech")])
def test_production_mode_requires_url_and_direct_expected_host(url, host, monkeypatch):
    monkeypatch.setattr(module.psycopg2, "connect", lambda *_a, **_k: pytest.fail("unapproved target connected"))
    with pytest.raises(ValueError):
        module.connect_production_target(url, host)


@pytest.mark.parametrize("url,expected", [
    (URL, "ep-other-123.us-east-2.aws.neon.tech"),
    (URL.replace(HOST, "ep-safe-123-pooler.us-east-2.aws.neon.tech"), HOST),
    (URL.replace("/neondb?", "/other?"), HOST),
    (URL.replace("neondb_owner:", "other:"), HOST),
    (URL.replace(":5432/neondb", ":5433/neondb"), HOST),
    (URL.replace("sslmode=verify-full", "sslmode=require"), HOST),
    (URL + "&hostaddr=127.0.0.1", HOST),
    (URL + "&service=other", HOST),
    (URL + "&options=-csearch_path%3Dother", HOST),
    (URL + "&dbname=other", HOST),
    (URL + "#fragment", HOST),
    (URL.replace("dummy-secret", "dummy@secret"), HOST),
    (URL.replace("dummy-secret", "dummy%ZZsecret"), HOST),
    (URL.replace("dummy-secret@", "@"), HOST),
    (URL.replace("postgresql://", "postgres://"), HOST),
    (URL.replace(HOST, "localhost"), HOST),
    (URL.replace(HOST, "ep-safe-123.us-east-2.aws.neon.tech.evil.test"), HOST),
    (URL + "\n", HOST),
])
def test_unsafe_production_urls_rejected_without_connection(url, expected, monkeypatch):
    monkeypatch.setattr(module.psycopg2, "connect", lambda *_a, **_k: pytest.fail("unsafe target connected"))
    with pytest.raises(ValueError) as exc:
        module.connect_production_target(url, expected)
    assert "dummy-secret" not in str(exc.value)
    assert url not in str(exc.value)


@pytest.mark.parametrize("key", module.PRODUCTION_ENV_OVERRIDES)
def test_libpq_target_overrides_are_rejected(key, monkeypatch):
    monkeypatch.setenv(key, "unsafe")
    with pytest.raises(ValueError, match="environment overrides"):
        module.validate_production_url(URL, HOST)


def mock_connection(monkeypatch, *, settings=None, identity=IDENTITY, ssl_in_use=True):
    conn = MagicMock()
    conn.get_dsn_parameters.return_value = SETTINGS if settings is None else settings
    conn.info.ssl_in_use = ssl_in_use
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = identity
    connect = MagicMock(return_value=conn)
    monkeypatch.setattr(module.psycopg2, "connect", connect)
    return conn, connect


def test_connected_production_identity_and_tls_verified_before_backfill(monkeypatch):
    conn, connect = mock_connection(monkeypatch)
    assert module.connect_production_target(URL, HOST) is conn
    connect.assert_called_once_with(URL, connect_timeout=20)
    query = conn.cursor.return_value.__enter__.return_value.execute.call_args.args[0]
    assert "current_database()" in query and "current_user" in query
    assert "inet_server_port()" in query and "pg_stat_ssl" not in query
    assert conn.info.ssl_in_use is True
    conn.rollback.assert_called_once()
    conn.close.assert_not_called()


@pytest.mark.parametrize("identity", [
    ("wrong", "neondb_owner", 5432),
    ("neondb", "wrong", 5432),
    ("neondb", "neondb_owner", 5433),
    None,
])
def test_connected_identity_mismatch_closes_connection(identity, monkeypatch):
    conn, _ = mock_connection(monkeypatch, identity=identity)
    with pytest.raises(RuntimeError, match="identity"):
        module.connect_production_target(URL, HOST)
    conn.close.assert_called_once()


@pytest.mark.parametrize("ssl_in_use", [False, None])
def test_client_tls_must_be_explicitly_true(ssl_in_use, monkeypatch):
    conn, _ = mock_connection(monkeypatch, ssl_in_use=ssl_in_use)
    with pytest.raises(RuntimeError, match="client connection is not using TLS"):
        module.connect_production_target(URL, HOST)
    conn.cursor.assert_not_called()
    conn.close.assert_called_once()


@pytest.mark.parametrize("override", [
    {"host": "other.example"}, {"sslmode": "require"},
    {"hostaddr": "127.0.0.1"}, {"service": "other"},
])
def test_effective_connection_override_closes_connection(override, monkeypatch):
    conn, _ = mock_connection(monkeypatch, settings={**SETTINGS, **override})
    with pytest.raises(RuntimeError, match="Effective production connection settings"):
        module.connect_production_target(URL, HOST)
    conn.cursor.assert_not_called()
    conn.close.assert_called_once()


@pytest.mark.parametrize("args,message", [
    (["--apply", "--expected-manifest-sha256", "a" * 64], "local"),
    (["--production", "--apply", "--expected-neon-host", HOST, "--expected-manifest-sha256", "a" * 64], "confirmation"),
    (["--production", "--apply", "--expected-neon-host", HOST, "--confirm-production-apply", module.PRODUCTION_APPLY_CONFIRMATION], "manifest"),
])
def test_cli_rejects_unapproved_apply_before_connection(args, message, monkeypatch):
    monkeypatch.setenv("WICKET_IDENTITY_DATABASE_URL", URL)
    monkeypatch.setattr(sys, "argv", ["backfill_wicket_identity_from_raw.py", *args])
    monkeypatch.setattr(module.psycopg2, "connect", lambda *_a, **_k: pytest.fail("unapproved apply connected"))
    with pytest.raises(SystemExit, match=message):
        module.main()


def test_production_dry_run_rolls_back_and_apply_commits_only_with_confirmation(monkeypatch, capsys):
    monkeypatch.setenv("WICKET_IDENTITY_DATABASE_URL", URL)
    conn = MagicMock()
    monkeypatch.setattr(module, "connect_production_target", MagicMock(return_value=conn))
    backfill = MagicMock(return_value={"raw_manifest_sha256": "a" * 64, "updated": 3})
    monkeypatch.setattr(module, "backfill", backfill)
    monkeypatch.setattr(sys, "argv", ["backfill_wicket_identity_from_raw.py", "--production", "--expected-neon-host", HOST])
    module.main()
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()
    assert "DRY RUN (rolled back)" in capsys.readouterr().out
    conn.reset_mock()
    monkeypatch.setattr(sys, "argv", ["backfill_wicket_identity_from_raw.py", "--production", "--expected-neon-host", HOST, "--apply", "--expected-manifest-sha256", "a" * 64, "--confirm-production-apply", module.PRODUCTION_APPLY_CONFIRMATION])
    module.main()
    conn.commit.assert_called_once()
    assert backfill.call_args.args[2] == "a" * 64
    assert "COMMITTED" in capsys.readouterr().out
