"""Regression tests for Step 5A global error handling, CORS on errors, and get_db cleanup."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc

from app.core.errors import is_database_unavailable
from app.db import database as db_module
from app.main import app


ALLOWED_ORIGIN = "http://localhost:5173"
DISALLOWED_ORIGIN = "https://evil.example"


class _FakePgError(Exception):
    def __init__(self, message: str, pgcode: str | None = None):
        super().__init__(message)
        self.pgcode = pgcode


def _failing_db(exc: Exception):
    session = MagicMock()
    session.query.side_effect = exc
    session.execute.side_effect = exc
    return session


def _request_with_failing_db(exc: Exception, path: str = "/matches", origin: str = ALLOWED_ORIGIN):
    def override():
        yield _failing_db(exc)

    app.dependency_overrides[db_module.get_db] = override
    try:
        client = TestClient(app, raise_server_exceptions=False)
        return client.get(path, headers={"Origin": origin})
    finally:
        app.dependency_overrides.pop(db_module.get_db, None)


def test_unexpected_exception_returns_sanitized_500_with_cors(caplog):
    secret = "SUPER_SECRET_TOKEN_XYZ"
    exc = RuntimeError(f"boom SELECT * FROM secrets WHERE token='{secret}'")
    with caplog.at_level(logging.ERROR, logger="cricketiq.errors"):
        resp = _request_with_failing_db(exc)

    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert secret not in resp.text
    assert "SELECT" not in resp.text
    assert "Traceback" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert resp.headers.get("access-control-allow-credentials") == "true"
    assert "x-total-count" in resp.headers.get("access-control-expose-headers", "").lower()
    assert secret not in caplog.text
    assert "RuntimeError" in caplog.text


def test_sqlalchemy_query_failure_returns_sanitized_500_without_leaking_params(caplog):
    secret_param = "pw_super_secret_456"
    sql = "SELECT * FROM players WHERE player_id = %(pid)s"
    exc = sa_exc.ProgrammingError(sql, {"pid": secret_param}, _FakePgError("column missing", "42703"))
    with caplog.at_level(logging.ERROR, logger="cricketiq.errors"):
        resp = _request_with_failing_db(exc, path="/matches")

    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert secret_param not in resp.text
    assert sql not in resp.text
    assert "column missing" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert secret_param not in caplog.text
    assert "SELECT * FROM players" not in caplog.text
    assert "ProgrammingError" in caplog.text
    assert "42703" in caplog.text


@pytest.mark.parametrize(
    "exc",
    [
        sa_exc.OperationalError(
            "SELECT 1", {"secret": "s1"}, _FakePgError("query canceled", "57014")
        ),
        sa_exc.OperationalError(
            "SELECT 1", {"secret": "s2"}, _FakePgError("deadlock detected", "40P01")
        ),
        sa_exc.OperationalError(
            "SELECT 1", {"secret": "s3"}, _FakePgError("lock not available", "55P03")
        ),
        sa_exc.OperationalError(
            "SELECT 1", {"secret": "s4"}, _FakePgError("auth failed", "28P01")
        ),
        sa_exc.OperationalError(
            "SELECT 1", {"secret": "s5"}, _FakePgError("ambiguous operational error", None)
        ),
    ],
)
def test_non_connectivity_operational_errors_return_500_not_503(exc):
    assert is_database_unavailable(exc) is False
    resp = _request_with_failing_db(exc)
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert "secret" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


@pytest.mark.parametrize(
    "exc",
    [
        sa_exc.OperationalError(
            "SELECT 1", {"dsn": "postgres://user:pw@host"}, _FakePgError("connection failure", "08006")
        ),
        sa_exc.OperationalError(
            "SELECT 1", None, _FakePgError("could not connect", "08001")
        ),
        sa_exc.OperationalError(
            "SELECT 1", None, _FakePgError("admin shutdown", "57P01")
        ),
        sa_exc.OperationalError(
            "SELECT 1", None, _FakePgError("cannot connect now", "57P03")
        ),
        sa_exc.OperationalError(
            "SELECT 1", None, _FakePgError("too many connections", "53300")
        ),
        sa_exc.OperationalError(
            "SELECT 1",
            None,
            _FakePgError("server closed the connection unexpectedly", None),
            connection_invalidated=True,
        ),
        sa_exc.DisconnectionError("connection dropped"),
        sa_exc.TimeoutError("QueuePool limit reached"),
    ],
)
def test_confirmed_db_connectivity_failures_return_sanitized_503_with_cors(exc):
    assert is_database_unavailable(exc) is True
    resp = _request_with_failing_db(exc)
    assert resp.status_code == 503
    assert resp.json() == {"detail": "Database temporarily unavailable"}
    assert "postgres://" not in resp.text
    assert "QueuePool" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert resp.headers.get("access-control-allow-credentials") == "true"


def test_disallowed_origin_gets_no_cors_allow_origin_on_error_responses():
    exc_500 = RuntimeError("unexpected")
    resp_500 = _request_with_failing_db(exc_500, origin=DISALLOWED_ORIGIN)
    assert resp_500.status_code == 500
    assert "access-control-allow-origin" not in resp_500.headers

    exc_503 = sa_exc.OperationalError("SELECT 1", None, _FakePgError("shutdown", "57P01"))
    resp_503 = _request_with_failing_db(exc_503, origin=DISALLOWED_ORIGIN)
    assert resp_503.status_code == 503
    assert "access-control-allow-origin" not in resp_503.headers


def test_response_validation_error_returns_sanitized_500_with_cors(caplog):
    session = MagicMock()
    # Missing required fields (team_1, team_2) triggers FastAPI ResponseValidationError.
    broken_row = SimpleNamespace(match_id=1)
    session.query.return_value.filter.return_value.first.return_value = broken_row

    def override():
        yield session

    app.dependency_overrides[db_module.get_db] = override
    try:
        client = TestClient(app, raise_server_exceptions=False)
        with caplog.at_level(logging.ERROR, logger="cricketiq.errors"):
            resp = client.get("/matches/1", headers={"Origin": ALLOWED_ORIGIN})
    finally:
        app.dependency_overrides.pop(db_module.get_db, None)

    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert "team_1" not in resp.text
    assert "ResponseValidationError" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert "ResponseValidationError" in caplog.text


def test_existing_404_409_422_contracts_preserved_with_cors(client):
    r404 = client.get("/matches/999999", headers={"Origin": ALLOWED_ORIGIN})
    assert r404.status_code == 404
    assert r404.json() == {"detail": "Match not found"}
    assert r404.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN

    r409 = client.get("/players/a1/vs-bowler", params={"bowler": "Harmeet"}, headers={"Origin": ALLOWED_ORIGIN})
    assert r409.status_code == 409
    assert r409.json()["detail"]["player_ids"] == ["h1", "h2"]
    assert r409.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN

    r422 = client.get("/matches/0", headers={"Origin": ALLOWED_ORIGIN})
    assert r422.status_code == 422
    assert isinstance(r422.json()["detail"], list)
    assert r422.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


def test_get_db_normal_flow_closes_without_rollback(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    with pytest.raises(StopIteration):
        next(gen)
    session.rollback.assert_not_called()
    session.close.assert_called_once()


def test_get_db_rolls_back_and_closes_on_exception(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    original = RuntimeError("query failed")
    with pytest.raises(RuntimeError, match="query failed") as exc_info:
        gen.throw(original)
    assert exc_info.value is original
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_get_db_preserves_original_exception_when_rollback_fails(monkeypatch, caplog):
    session = MagicMock()
    session.rollback.side_effect = RuntimeError("rollback failed with secret_dsn")
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    original = ValueError("original boom")
    with caplog.at_level(logging.WARNING, logger="cricketiq.database"):
        with pytest.raises(ValueError, match="original boom") as exc_info:
            gen.throw(original)
    assert exc_info.value is original
    session.rollback.assert_called_once()
    session.close.assert_called_once()
    assert "secret_dsn" not in caplog.text


def test_get_db_preserves_original_exception_when_rollback_and_close_fail(monkeypatch, caplog):
    session = MagicMock()
    session.rollback.side_effect = RuntimeError("rollback failed secret_rb")
    session.close.side_effect = RuntimeError("close failed secret_cl")
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    original = ValueError("original error")
    with caplog.at_level(logging.WARNING, logger="cricketiq.database"):
        with pytest.raises(ValueError, match="original error") as exc_info:
            gen.throw(original)
    assert exc_info.value is original
    session.rollback.assert_called_once()
    session.close.assert_called_once()
    assert "secret_rb" not in caplog.text
    assert "secret_cl" not in caplog.text


def test_get_db_preserves_original_exception_when_close_fails_after_rollback(monkeypatch, caplog):
    session = MagicMock()
    session.close.side_effect = RuntimeError("close failed secret_cl2")
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    original = ValueError("original query error")
    with caplog.at_level(logging.WARNING, logger="cricketiq.database"):
        with pytest.raises(ValueError, match="original query error") as exc_info:
            gen.throw(original)
    assert exc_info.value is original
    session.rollback.assert_called_once()
    session.close.assert_called_once()
    assert "secret_cl2" not in caplog.text


def test_get_db_propagates_close_failure_when_no_prior_exception(monkeypatch):
    session = MagicMock()
    close_err = RuntimeError("close failed cleanly")
    session.close.side_effect = close_err
    monkeypatch.setattr(db_module, "SessionLocal", lambda: session)
    gen = db_module.get_db()
    assert next(gen) is session
    with pytest.raises(RuntimeError, match="close failed cleanly") as exc_info:
        next(gen)
    assert exc_info.value is close_err
    session.rollback.assert_not_called()
    session.close.assert_called_once()
