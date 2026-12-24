"""One error shape everywhere: {"error": {"code": ..., "message": ...}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException

log = logging.getLogger("geopulse")

MAX_BODY_BYTES = 256 * 1024
CODES = {
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    411: "length_required",
    413: "too_large",
    422: "invalid_request",
    429: "rate_limited",
    503: "unavailable",
}


def error_response(status: int, message: str, headers: dict | None = None) -> JSONResponse:
    body = {"error": {"code": CODES.get(status, "error"), "message": message}}
    return JSONResponse(body, status_code=status, headers=headers)


class SafetyMiddleware:
    """Refuses oversized bodies and turns crashes into our JSON error.

    It sits inside the CORS middleware, so browsers can read these responses too.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = dict(scope["headers"])
        length = headers.get(b"content-length", b"0")
        if b"transfer-encoding" in headers:  # no declared size, so it cannot be checked up front
            return await error_response(411, "Send a Content-Length header.")(scope, receive, send)
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return await error_response(413, "The request is too large.")(scope, receive, send)

        started = False

        async def tracked_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception:
            log.exception("unhandled error on %s", scope["path"])
            if started:
                raise
            await error_response(500, "Something went wrong on our side.")(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return error_response(exc.status_code, str(exc.detail), getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(part) for part in first["loc"] if part not in ("body", "query", "path"))
        return error_response(422, f"{field}: {first['msg']}" if field else first["msg"])

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(_: Request, exc: RateLimitExceeded):
        return error_response(429, f"Too many requests. The limit is {exc.detail}.", {"Retry-After": "60"})
