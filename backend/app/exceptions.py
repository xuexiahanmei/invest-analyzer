"""Domain errors + global exception handlers.

Equivalent to the template's GlobalExceptionHandler: every error is rendered as
an ApiResponse with the matching HTTP status.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.schemas.common import ApiResponse

log = logging.getLogger("invest.exceptions")


class AppError(Exception):
    """Base application error. Subclasses set status_code / code."""

    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, details: str | None = None):
        self.message = message
        self.details = details or message
        super().__init__(message)


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"


class UpstreamError(AppError):
    """Something outside this app failed: the claude CLI, or a data source."""

    status_code = 502
    code = "UPSTREAM_ERROR"


def _json(status_code: int, message: str, code: str, details: str | None) -> JSONResponse:
    payload = ApiResponse.fail(message=message, code=code, details=details)
    return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(_: Request, exc: AppError):
        return _json(exc.status_code, exc.message, exc.code, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError):
        errs = exc.errors()
        first = errs[0] if errs else {}
        loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        msg = first.get("msg", "Validation failed")
        message = f"{loc}: {msg}" if loc else msg
        return _json(400, message, "VALIDATION_ERROR", "One or more fields have validation errors")

    @app.exception_handler(Exception)
    async def _handle_generic(_: Request, exc: Exception):
        log.exception("Unhandled error: %s", exc)
        return _json(500, "An unexpected error occurred", "INTERNAL_ERROR", str(exc))
