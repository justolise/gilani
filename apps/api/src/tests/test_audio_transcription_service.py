"""Provider selection, input validation, and output limits for chat audio transcription."""

from __future__ import annotations

import pytest

from api.core.config import settings
from api.core.errors import AppError
from api.services import audio_transcription_service as service


@pytest.mark.parametrize(
    ("candidates", "expected"),
    [
        ([("usage_metadata.audio_seconds", 1.5)], (1.5, "usage_metadata.audio_seconds")),
        ([("response.audio_duration_seconds", "75.5")], (75.5, "response.audio_duration_seconds")),
        (
            [
                ("usage.audio_seconds", float("nan")),
                ("usage.duration_seconds", 0),
                ("response.duration", 90),
            ],
            (90.0, "response.duration"),
        ),
        ([("response.duration", True), ("usage.seconds", -3)], (None, None)),
        ([("response.duration", "infinite")], (None, None)),
        ([("response.duration", "1e1000")], (None, None)),
    ],
)
def test_audio_duration_requires_a_finite_positive_provider_value(
    candidates: list[tuple[str, object]],
    expected: tuple[float | None, str | None],
) -> None:
    assert service._extract_audio_duration(candidates) == expected


def _valid_wav() -> bytes:
    return b"RIFF" + (36).to_bytes(4, "little") + b"WAVE" + b"fmt " + b"\x00" * 20


@pytest.mark.parametrize(
    ("mime", "data"),
    [
        ("audio/mpeg", b"ID3\x04\x00\x00\x00\x00\x00\x00"),
        ("audio/mp4", b"\x00\x00\x00\x18ftypM4A "),
        ("audio/wav", _valid_wav()),
        ("audio/x-wav", _valid_wav()),
        ("audio/webm", b"\x1a\x45\xdf\xa3webm"),
        ("audio/ogg", b"OggS\x00audio"),
        ("audio/flac", b"fLaC\x00audio"),
        ("audio/aac", b"\xff\xf1\x50\x80"),
    ],
)
def test_accepts_supported_audio_signatures(mime: str, data: bytes) -> None:
    assert service.has_valid_audio_signature(data, mime)


@pytest.mark.parametrize(
    ("provider", "credentials", "expected"),
    [
        ("gemini", {"gemini_api_key": "gemini-key", "groq_api_key": "groq-key"}, "gemini"),
        ("groq", {"groq_api_key": "groq-key", "gemini_api_key": "gemini-key"}, "groq"),
        ("openai", {"openai_api_key": "openai-key", "gemini_api_key": "gemini-key"}, "openai"),
        ("anthropic", {"gemini_api_key": "gemini-key", "groq_api_key": "groq-key"}, "gemini"),
        ("fallback", {"groq_api_key": "groq-key", "openai_api_key": "openai-key"}, "groq"),
    ],
)
@pytest.mark.asyncio
async def test_prefers_configured_provider_and_uses_available_fallback(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    credentials: dict[str, str],
    expected: str,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", provider)
    for key in ("gemini_api_key", "groq_api_key", "openai_api_key"):
        monkeypatch.setattr(settings, key, credentials.get(key, ""))

    called: list[str] = []

    async def fake_gemini(*_args: object) -> tuple[str, dict]:
        called.append("gemini")
        return "  recognised words  ", {}

    async def fake_openai_compatible(**kwargs: object) -> tuple[str, dict]:
        called.append(str(kwargs["provider"]))
        return " recognised words ", {}

    monkeypatch.setattr(service, "_transcribe_with_gemini", fake_gemini)
    monkeypatch.setattr(service, "_transcribe_with_openai_compatible", fake_openai_compatible)

    result = await service.transcribe_audio_attachment(_valid_wav(), "audio/wav", "voice.wav")

    assert result == "recognised words"
    assert called == [expected]


@pytest.mark.asyncio
async def test_returns_clear_error_when_no_transcription_provider_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")

    with pytest.raises(AppError) as exc_info:
        await service.transcribe_audio_attachment(_valid_wav(), "audio/wav", "voice.wav")

    assert exc_info.value.code == "AUDIO_TRANSCRIPTION_UNAVAILABLE"
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_rejects_invalid_audio_signature_before_provider_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "gemini-key")

    with pytest.raises(AppError) as exc_info:
        await service.transcribe_audio_attachment(b"not audio", "audio/wav", "voice.wav")

    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_truncates_excessively_long_transcripts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "gemini-key")

    async def fake_gemini(*_args: object) -> tuple[str, dict]:
        return "x" * (service.MAX_AUDIO_TRANSCRIPT_CHARS + 20), {}

    monkeypatch.setattr(service, "_transcribe_with_gemini", fake_gemini)

    result = await service.transcribe_audio_attachment(_valid_wav(), "audio/wav", "voice.wav")

    assert len(result) > service.MAX_AUDIO_TRANSCRIPT_CHARS
    assert result.startswith("x" * service.MAX_AUDIO_TRANSCRIPT_CHARS)
    assert "Transcript truncated" in result
