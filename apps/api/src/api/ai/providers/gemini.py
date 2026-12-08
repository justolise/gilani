"""
Google Gemini LLM adapter.

Uses the official `google-genai` SDK behind the LLMProvider protocol.
All credentials and model defaults come from environment variables only.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import (
    ChatMessage,
    LLMProvider,
    StreamChunk,
    execute_tool_calls,
    resolve_tool_spec,
)
from api.core.errors import RateLimitError


class _GeminiRateLimitError(RateLimitError):
    """Raised when Gemini returns a 429 quota error."""

    pass


class GeminiProvider(LLMProvider):
    """
    Google Gemini streaming adapter (google-genai SDK).

    Required env vars (read from settings at construction time):
      GEMINI_API_KEY   — API key
      GEMINI_MODEL     — e.g. "gemini-2.5-flash" (default)
    """

    def __init__(self, api_key: str, default_model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY must not be empty.")
        self._api_key = api_key
        self._default_model = default_model

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str = "",
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        tools: dict[str, Any] | None = None,
        response_schema: type[Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        try:
            import google.genai as genai  # type: ignore[import-untyped]
            from google.genai import types as gtypes  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "Install google-genai to use GeminiProvider: uv add google-genai"
            ) from exc

        client = genai.Client(api_key=self._api_key)
        resolved_model = model or self._default_model

        # Build Gemini content list
        contents: list[gtypes.Content] = []
        for msg in messages:
            role = "user" if msg.role != "assistant" else "model"
            parts: list[gtypes.Part] = []
            for p in msg.parts:
                if p.get("type") == "inline_data":
                    parts.append(gtypes.Part.from_bytes(data=p["data"], mime_type=p["mime_type"]))
            parts.append(gtypes.Part(text=msg.content))
            contents.append(gtypes.Content(role=role, parts=parts))

        gemini_tools: list[gtypes.Tool] | None = None
        if tools and response_schema is None:
            declarations = [
                gtypes.FunctionDeclaration(
                    name=spec.name,
                    description=spec.description,
                    parameters_json_schema=spec.parameters,
                )
                for name, raw in tools.items()
                for spec in [resolve_tool_spec(name, raw)]
            ]
            if declarations:
                gemini_tools = [gtypes.Tool(function_declarations=declarations)]

        config_kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_output_tokens": 8192,
            "system_instruction": system_prompt if system_prompt else None,
            "response_mime_type": "application/json" if response_schema is not None else None,
            "response_schema": response_schema,
        }
        if gemini_tools is not None:
            config_kwargs["tools"] = gemini_tools
            config_kwargs["automatic_function_calling"] = gtypes.AutomaticFunctionCallingConfig(
                disable=True
            )
        config = gtypes.GenerateContentConfig(**config_kwargs)

        steps_limit = max(1, max_steps)
        cumulative_tokens = 0
        final_step = 1
        last_finish_reason = "stop"

        try:
            for step in range(1, steps_limit + 1):
                final_step = step
                step_tokens = 0
                step_finish_reason = "stop"
                model_parts: list[gtypes.Part] = []
                pending_calls: list[tuple[str, str, dict[str, Any]]] = []

                # pyrefly: ignore[not-iterable]
                stream_resp = await client.aio.models.generate_content_stream(
                    model=resolved_model,
                    contents=contents,
                    config=config,
                )
                async for chunk in stream_resp:
                    delta = chunk.text or ""
                    usage_meta = getattr(chunk, "usage_metadata", None)
                    chunk_tokens = getattr(usage_meta, "total_token_count", 0) or 0
                    if chunk_tokens:
                        step_tokens = chunk_tokens

                    candidates = getattr(chunk, "candidates", None) or []
                    if candidates:
                        raw_fr = getattr(candidates[0], "finish_reason", None)
                        if raw_fr is not None:
                            fr_str = str(getattr(raw_fr, "value", raw_fr)).lower()
                            if "max_tokens" in fr_str or "length" in fr_str:
                                step_finish_reason = "max_tokens"
                    if candidates and getattr(candidates[0], "content", None):
                        raw_parts = getattr(candidates[0].content, "parts", None) or []
                        for part in raw_parts:
                            if getattr(part, "function_call", None) is not None:
                                model_parts.append(part)
                                fc = part.function_call
                                call_id = (
                                    getattr(fc, "id", None)
                                    or f"call_{step}_{len(pending_calls) + 1}"
                                )
                                fc_args = dict(getattr(fc, "args", None) or {})
                                assert fc is not None
                                pending_calls.append((call_id, fc.name or "", fc_args))
                            elif getattr(part, "thought", False):
                                model_parts.append(part)

                    if delta:
                        yield StreamChunk(
                            text=delta,
                            is_final=False,
                            total_tokens=cumulative_tokens + step_tokens,
                            step=step,
                        )

                cumulative_tokens += step_tokens

                if pending_calls and tools and step < steps_limit:
                    call_records, result_records = await execute_tool_calls(tools, pending_calls)
                    yield StreamChunk(
                        text="",
                        is_final=False,
                        finish_reason="tool_calls",
                        total_tokens=cumulative_tokens,
                        step=step,
                        tool_calls=call_records,
                        tool_results=result_records,
                    )
                    contents.append(gtypes.Content(role="model", parts=model_parts))
                    response_parts = [
                        gtypes.Part.from_function_response(
                            name=res["toolName"],
                            response=res["result"],
                        )
                        for res in result_records
                    ]
                    contents.append(gtypes.Content(role="user", parts=response_parts))
                    continue

                last_finish_reason = "tool_calls" if pending_calls else step_finish_reason
                break
        except Exception as exc:
            msg = str(exc)
            if (
                "429" in msg
                or "503" in msg
                or "unavailable" in msg.lower()
                or "quota" in msg.lower()
                or "rate" in msg.lower()
            ):
                raise _GeminiRateLimitError(
                    "Gemini is temporarily busy or quota exceeded. Please try again shortly."
                ) from exc
            raise

        yield StreamChunk(
            text="",
            is_final=True,
            finish_reason=last_finish_reason,
            total_tokens=cumulative_tokens,
            step=final_step,
        )
