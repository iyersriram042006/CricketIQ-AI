"""Read-only local acceptance or wicket rehearsal connection for verification."""

import ipaddress
import os
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import psycopg2


ACCEPTANCE_DATABASE = "cricketiq_phase3_acceptance"
REHEARSAL_DATABASE = "cricketiq_wicket_identity_rehearsal_3g2b"
AUTHORIZED_DATABASES = frozenset({ACCEPTANCE_DATABASE, REHEARSAL_DATABASE})


def verified_readonly_url() -> str:
    raw_url = os.environ.get("VERIFY_DATABASE_URL")
    if not raw_url:
        raise SystemExit(
            "Set VERIFY_DATABASE_URL explicitly to an authorized local verification database."
        )
    try:
        parts = urlsplit(raw_url)
        host, port, user = parts.hostname, parts.port, parts.username
    except ValueError as exc:
        raise SystemExit("Malformed VERIFY_DATABASE_URL; use an explicit local PostgreSQL URL.") from exc
    if (
        parts.scheme != "postgresql"
        or host not in {"localhost", "127.0.0.1"}
        or port is None
        or port < 1
        or not user
        or parts.path.removeprefix("/") not in AUTHORIZED_DATABASES
        or parts.query
        or parts.fragment
    ):
        raise SystemExit(
            "VERIFY_DATABASE_URL must identify local acceptance or wicket identity rehearsal "
            "with an explicit user and port, and no query or fragment."
        )
    query = "options=" + quote("-c default_transaction_read_only=on")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def connect_readonly(url: str):
    """Check the connected server identity before returning a read-only session."""
    parts = urlsplit(url)
    conn = psycopg2.connect(url, connect_timeout=30)
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user, host(inet_server_addr()), "
                "inet_server_port(), current_setting('transaction_read_only')"
            )
            database, user, server_host, server_port, read_only = cur.fetchone()
        if (
            database != parts.path.removeprefix("/")
            or database not in AUTHORIZED_DATABASES
            or user != unquote(parts.username)
            or not server_host
            or not ipaddress.ip_address(server_host).is_loopback
            or server_port != parts.port
            or read_only != "on"
        ):
            raise RuntimeError("Connected database identity or read-only mode is not the approved local verification target.")
        return conn
    except Exception:
        conn.close()
        raise
