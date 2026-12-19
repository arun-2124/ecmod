"""Domain exceptions and uniform JSON error envelope for Oculatch."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class OculatchError(Exception):
    """Base application exception rendered into the uniform error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class NotFoundError(OculatchError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__("NOT_FOUND", message, status.HTTP_404_NOT_FOUND, details)


class ConflictError(OculatchError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__("CONFLICT", message, status.HTTP_409_CONFLICT, details)


class InvalidStateError(OculatchError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__("INVALID_STATE", message, status.HTTP_400_BAD_REQUEST, details)


class PrivacyViolationError(OculatchError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(
            "PRIVACY_VIOLATION",
            message,
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            details,
        )


class AuthError(OculatchError):
    def __init__(self, message: str = "Unauthorized access to protected evaluation endpoint.") -> None:
        super().__init__("UNAUTHORIZED", message, status.HTTP_401_UNAUTHORIZED)


def build_error_response(
    request: Request,
    code: str,
    message: str,
    status_code: int,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "req_unknown")
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": request_id,
            }
        },
    )


async def oculatch_error_handler(request: Request, exc: OculatchError) -> JSONResponse:
    return build_error_response(request, exc.code, exc.message, exc.status_code, exc.details)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    sanitized_details: list[dict[str, Any]] = []
    for err in exc.errors():
        sanitized_details.append(
            {
                "loc": [str(part) for part in err.get("loc", [])],
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
        )
    # Detect explicit privacy violations raised inside Pydantic validators
    is_privacy = any("privacy" in d["msg"].lower() or "forbidden" in d["msg"].lower() for d in sanitized_details)
    return build_error_response(
        request,
        code="PRIVACY_VIOLATION" if is_privacy else "VALIDATION_ERROR",
        message="Request rejected by privacy firewall." if is_privacy else "Request payload failed validation.",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        details=sanitized_details,
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return build_error_response(
        request,
        code="HTTP_ERROR",
        message=str(exc.detail),
        status_code=exc.status_code,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return build_error_response(
        request,
        code="INTERNAL_ERROR",
        message="An unexpected internal server error occurred.",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
