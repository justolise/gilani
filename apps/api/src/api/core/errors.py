import logging
import re
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")
logger = logging.getLogger(__name__)
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")


class RequestIDMiddleware:
    """Pure ASGI middleware attaching a correlation request_id to every request and response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Accept only short, printable identifiers. This prevents log/header
        # injection while allowing trusted gateways to propagate a UUID.
        supplied_id = ""
        for raw_key, raw_val in scope.get("headers", []):
            if raw_key.lower() == b"x-request-id":
                supplied_id = raw_val.decode("latin-1").strip()
                break

        req_id = supplied_id if _REQUEST_ID_PATTERN.fullmatch(supplied_id) else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        scope.setdefault("state", {})["request_id"] = req_id

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = req_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id_ctx.reset(token)


class AppError(Exception):
    """Base application error mapped to the standard GilaniAI error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__("UNAUTHORIZED", message, status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__("FORBIDDEN", message, status.HTTP_403_FORBIDDEN)


class NotFoundError(AppError):
    def __init__(self, message: str = "The requested resource was not found.") -> None:
        super().__init__("RESOURCE_NOT_FOUND", message, status.HTTP_404_NOT_FOUND)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict.") -> None:
        super().__init__("CONFLICT", message, status.HTTP_409_CONFLICT)


class BadRequestError(AppError):
    def __init__(self, message: str = "Bad request.") -> None:
        super().__init__("BAD_REQUEST", message, status.HTTP_400_BAD_REQUEST)


class RateLimitError(AppError):
    def __init__(self, message: str = "Rate limit exceeded.") -> None:
        super().__init__("RATE_LIMITED", message, status.HTTP_429_TOO_MANY_REQUESTS)


class UnprocessableEntityError(AppError):
    def __init__(self, message: str = "Unprocessable entity.") -> None:
        super().__init__("UNPROCESSABLE_ENTITY", message, status.HTTP_422_UNPROCESSABLE_CONTENT)


class PayloadTooLargeError(AppError):
    def __init__(self, message: str = "Payload too large.") -> None:
        super().__init__("PAYLOAD_TOO_LARGE", message, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)


class ServiceUnavailableError(AppError):
    def __init__(self, message: str = "Service temporarily unavailable.") -> None:
        super().__init__("SERVICE_UNAVAILABLE", message, status.HTTP_503_SERVICE_UNAVAILABLE)


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or request_id_ctx.get() or str(uuid.uuid4())


def _error_envelope(request: Request, code: str, message: str) -> dict[str, dict[str, str]]:
    req_id = _request_id(request)
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": req_id,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers that never leak internals."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        response = JSONResponse(
            status_code=exc.status_code,
            content=_error_envelope(request, exc.code, exc.message),
        )
        response.headers["X-Request-ID"] = _request_id(request)
        return response

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        response = JSONResponse(
            status_code=exc.status_code,
            content=_error_envelope(request, f"HTTP_{exc.status_code}", exc.detail),
        )
        response.headers["X-Request-ID"] = _request_id(request)
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        response = JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_envelope(request, "VALIDATION_ERROR", "Invalid request payload."),
        )
        response.headers["X-Request-ID"] = _request_id(request)
        return response

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "") or request_id_ctx.get()
        logger.exception(
            "Unhandled API exception",
            extra={"extra": {"request_id": req_id, "path": request.url.path}},
        )
        response = JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_envelope(
                request,
                "INTERNAL_SERVER_ERROR",
                "An unexpected error occurred.",
            ),
        )
        response.headers["X-Request-ID"] = req_id
        return response
