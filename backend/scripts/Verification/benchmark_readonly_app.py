"""Isolated benchmark ASGI entry point; validate every application DB checkout."""

import ipaddress
import os
from urllib.parse import unquote, urlsplit

from sqlalchemy import event

from local_readonly import verified_readonly_url

approved_url = verified_readonly_url()
if os.environ.get('DATABASE_URL') != approved_url:
    raise RuntimeError('Benchmark application database URL differs from approved local read-only target')

from app.db.database import engine  # noqa: E402
from app.main import app  # noqa: E402

parts = urlsplit(approved_url)


@event.listens_for(engine, 'checkout')
def verify_checkout(dbapi_connection, _connection_record, _connection_proxy):
    try:
        with dbapi_connection.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user, host(inet_server_addr()), "
                "inet_server_port(), current_setting('transaction_read_only'), "
                "current_setting('application_name')"
            )
            database, user, host, port, read_only, application_name = cur.fetchone()
        if (
            database != parts.path.removeprefix('/')
            or user != unquote(parts.username)
            or not host
            or not ipaddress.ip_address(host).is_loopback
            or port != parts.port
            or read_only != 'on'
            or application_name != os.environ.get('PGAPPNAME')
        ):
            raise RuntimeError('Benchmark application connection is not the approved read-only local database')
    finally:
        dbapi_connection.rollback()
