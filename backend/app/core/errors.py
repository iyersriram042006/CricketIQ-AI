"""Global ASGI error handling middleware and conservative DB error classification."""

import logging
import traceback

from sqlalchemy import exc as sa_exc
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("cricketiq.errors")

INTERNAL_ERROR_DETAIL = "Internal server error"
DB_UNAVAILABLE_DETAIL = "Database temporarily unavailable"

# PostgreSQL SQLSTATE codes that reliably indicate connectivity or availability loss.
_UNAVAILABLE_PGCODES = frozenset({
    "57P01",  # admin_shutdown
    "57P02",  # crash_shutdown
    "57P03",  # cannot_connect_now
    "53300",  # too_many_connections
})


def is_database_unavailable(exc: BaseException) -> bool:
    """Return True only for confirmed database connectivity or availability failures."""
    if isinstance(exc, (sa_exc.DisconnectionError, sa_exc.TimeoutError)):
        return True
    if isinstance(exc, sa_exc.DBAPIError):
        orig = getattr(exc, "orig", None)
        pgcode = getattr(orig, "pgcode", None)
        if pgcode is not None:
            return pgcode.startswith("08") or pgcode in _UNAVAILABLE_PGCODES
        if getattr(exc, "connection_invalidated", False):
            return True
    return False


def _format_safe_frames(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return "none"
    return " -> ".join(f"{frame.filename}:{frame.lineno}:{frame.name}" for frame in frames[-8:])


class ErrorHandlingMiddleware:
    """Catch unhandled exceptions inside CORSMiddleware and return sanitized JSON."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:
            method = scope.get("method", "UNKNOWN")
            path = scope.get("path", "")

            if isinstance(exc, sa_exc.SQLAlchemyError):
                unavailable = is_database_unavailable(exc)
                status_code = 503 if unavailable else 500
                detail = DB_UNAVAILABLE_DETAIL if unavailable else INTERNAL_ERROR_DETAIL
                orig = getattr(exc, "orig", None)
                pgcode = getattr(orig, "pgcode", None)
                invalidated = getattr(exc, "connection_invalidated", False)
                # Deliberately omit str(exc)/exc_info so SQL text and parameters are never logged.
                logger.error(
                    "Database error: method=%s path=%s status=%d exc_type=%s pgcode=%s connection_invalidated=%s",
                    method,
                    path,
                    status_code,
                    type(exc).__name__,
                    pgcode,
                    invalidated,
                )
            else:
                status_code = 500
                detail = INTERNAL_ERROR_DETAIL
                # Log type and stack frame locations only; omit exception message/values.
                logger.error(
                    "Unhandled exception: method=%s path=%s status=%d exc_type=%s frames=%s",
                    method,
                    path,
                    status_code,
                    type(exc).__name__,
                    _format_safe_frames(exc),
                )

            if response_started:
                # Headers are already sent; propagate to preserve ASGI protocol integrity.
                # Note: upstream server logging (e.g., ServerErrorMiddleware/Uvicorn) is
                # outside this middleware's sanitization scope.
                raise

            response = JSONResponse({"detail": detail}, status_code=status_code)
            await response(scope, receive, send)
