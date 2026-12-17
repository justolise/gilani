"""Unit tests for OpenTelemetry setup and span helper."""

from __future__ import annotations

from api.core.telemetry import setup_telemetry, trace_span
from api.main import app


def test_setup_telemetry_and_trace_span_are_safe():
    setup_telemetry(app)
    with trace_span("test.chat.stream", {"curriculum": "KCSE", "model": "gemini-2.5-flash"}):
        assert True
