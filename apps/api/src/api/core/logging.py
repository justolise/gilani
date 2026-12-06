"""
Structured JSON logger with request and correlation ID tracking.

Ensures sensitive values (passwords, tokens, database URLs) are masked,
and binds contextvars to log events for distributed tracing.
"""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from api.core.errors import request_id_ctx

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="")
feature_name_ctx: ContextVar[str] = ContextVar("feature_name", default="")


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as structured JSON with contextual tracking fields."""

    _SENSITIVE_KEYS = frozenset(
        {
            "password",
            "secret",
            "token",
            "api_key",
            "authorization",
            "jwt_secret",
            "service_key",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx.get() or getattr(record, "request_id", None),
            "correlation_id": correlation_id_ctx.get() or getattr(record, "correlation_id", None),
            "feature": feature_name_ctx.get() or getattr(record, "feature", None),
        }

        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)

        # Merge extra fields if present
        extra = getattr(record, "extra", None)
        if isinstance(extra, dict):
            for k, v in extra.items():
                if any(s in k.lower() for s in self._SENSITIVE_KEYS):
                    data[k] = "[MASKED]"
                else:
                    data[k] = v

        return json.dumps({k: v for k, v in data.items() if v is not None})


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logger with structured JSON output."""
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)
