"""Lightweight OpenTelemetry tracing setup for GilaniAI FastAPI and AI pipelines."""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI

logger = logging.getLogger(__name__)
_INITIALIZED = False


def setup_telemetry(app: FastAPI) -> None:
    """Instrument FastAPI with OpenTelemetry when available."""
    global _INITIALIZED
    if _INITIALIZED:
        return
    try:
        from opentelemetry import trace  # type: ignore[import-untyped]
        from opentelemetry.instrumentation.fastapi import (  # type: ignore[import-untyped]
            FastAPIInstrumentor,
        )
        from opentelemetry.sdk.resources import Resource  # type: ignore[import-untyped]
        from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-untyped]

        resource = Resource.create(
            {
                "service.name": os.getenv("OTEL_SERVICE_NAME", "gilani-api"),
                "deployment.environment": os.getenv("ENVIRONMENT", "development"),
            }
        )
        provider = TracerProvider(resource=resource)
        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(
            app,
            excluded_urls="healthz,readyz",
        )
        _INITIALIZED = True
    except Exception as exc:
        logger.debug("OpenTelemetry instrumentation skipped: %s", exc)


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Generator[Any, None, None]:
    """Start an OpenTelemetry span when SDK is available; no-op otherwise."""
    try:
        from opentelemetry import trace  # type: ignore[import-untyped]

        tracer = trace.get_tracer("gilani.api")
        with tracer.start_as_current_span(name) as span:
            if attributes:
                for k, v in attributes.items():
                    if v is not None:
                        span.set_attribute(k, str(v))
            yield span
    except Exception:
        yield None
