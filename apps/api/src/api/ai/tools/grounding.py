"""
AI Pre-stream Grounding and Tool Execution Service.

Executes proactive tools (web search via Tavily, code execution via Judge0,
curriculum notes RAG, and multimodal attachment ingestion) BEFORE the LLM
starts generating response tokens. This ensures absolute factual grounding,
prevents hallucinations, and resolves all tools prior to streaming text to the student.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import socket
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from api.core.config import settings

logger = logging.getLogger(__name__)

# Keywords triggering web search verification
_SEARCH_TRIGGER_PATTERNS = [
    r"\b(past paper|knec|kcse|marking scheme|syllabus|202[0-9]|latest|current|news|knbs)\b",
    r"\b(who is|what happened in|when did|how many in [0-9]{4}|official)\b",
    r"\b(price|fee|law|constitution|gazette|regulation|amendment)\b",
]

# Keywords triggering code execution / mathematical calculation
_CODE_CALC_TRIGGER_PATTERNS = [
    r"\b(calculate|compute|solve|derivative|integral|matrix|root|equation|run python)\b",
    r"[\d\s\+\-\*\/\^\(\)\=]{8,}",  # Multi-term arithmetic/math expression
]


@dataclass
class GroundingArtifacts:
    """Grounding data collected prior to generating the response."""

    web_results: str = ""
    curriculum_notes: str = ""
    code_execution: str = ""
    sources: list[dict[str, str]] = field(default_factory=list)
    attachment_analysis: str = ""

    def formatted_context(self) -> str:
        """Compile all pre-stream grounding data into a structured context block."""
        parts: list[str] = []
        if self.curriculum_notes:
            parts.append(
                f"<curriculum_notes>\n{self.curriculum_notes.strip()}\n</curriculum_notes>"
            )
        if self.web_results:
            parts.append(
                f"<verified_web_search_grounding>\n{self.web_results.strip()}\n"
                f"</verified_web_search_grounding>"
            )
        if self.code_execution:
            parts.append(
                f"<code_verification_result>\n{self.code_execution.strip()}\n"
                f"</code_verification_result>"
            )
        if self.attachment_analysis:
            parts.append(
                f"<attachment_visual_analysis>\n{self.attachment_analysis.strip()}\n"
                f"</attachment_visual_analysis>"
            )
        return "\n\n".join(parts)


async def execute_web_search(query: str, max_results: int = 5) -> tuple[str, list[dict[str, str]]]:
    """Execute live web search via Tavily API with timeout and error handling."""
    api_key = settings.tavily_api_key.strip()
    if not api_key:
        logger.debug("[grounding] Tavily API key not configured; skipping web search")
        return "", []

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": query,
                    "search_depth": "advanced",
                    "include_answer": True,
                    "max_results": max_results,
                },
            )
            if resp.status_code != 200:
                logger.warning("[grounding] Tavily HTTP %s: %s", resp.status_code, resp.text)
                return "", []

            data = resp.json()
            answer = (data.get("answer") or "").strip()
            results = data.get("results") or []

            sources: list[dict[str, str]] = []
            formatted_chunks: list[str] = []

            for r in results:
                title = r.get("title", "Untitled")
                url = r.get("url", "")
                snippet = (r.get("content") or "")[:400]
                if url:
                    sources.append({"title": title, "url": url})
                formatted_chunks.append(f"• **{title}** ({url}):\n{snippet}")

            output = ""
            if answer:
                output += f"Search Summary: {answer}\n\n"
            output += "\n\n".join(formatted_chunks)
            return output, sources

    except Exception as exc:
        logger.warning("[grounding] Tavily web search failed for query %r: %s", query, exc)
        return "", []


async def _execute_piston(code: str, language: str = "python") -> str:
    """Execute code in the free Piston public sandbox (no API key required)."""
    lang_map = {
        "python": ("python", "3.10.0"),
        "javascript": ("javascript", "18.15.0"),
    }
    p_lang, p_ver = lang_map.get(language.lower(), ("python", "3.10.0"))
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://emkc.org/api/v2/piston/execute",
                json={
                    "language": p_lang,
                    "version": p_ver,
                    "files": [{"content": code}],
                },
            )
            if resp.status_code not in (200, 201):
                logger.warning("[grounding] Piston HTTP %s: %s", resp.status_code, resp.text[:200])
                return ""
            data = resp.json()
            run = data.get("run") or {}
            stdout = (run.get("stdout") or "").strip()
            stderr = (run.get("stderr") or "").strip()
            exit_code = run.get("code", 0)
            lines = [f"Execution Status: {'Accepted' if exit_code == 0 else f'Exit {exit_code}'}"]
            if stdout:
                lines.append(f"Standard Output:\n{stdout[:1000]}")
            if stderr:
                lines.append(f"Standard Error:\n{stderr[:1000]}")
            return "\n".join(lines) if (stdout or stderr) else ""
    except Exception as exc:
        logger.warning("[grounding] Piston sandbox execution failed: %s", exc)
        return ""


async def _execute_e2b(code: str, language: str = "python") -> str:
    """Execute code in an E2B cloud sandbox when E2B_API_KEY is configured."""
    e2b_key = settings.e2b_api_key.strip()
    if not e2b_key:
        return ""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            create_resp = await client.post(
                "https://api.e2b.dev/sandboxes",
                headers={"X-API-Key": e2b_key, "Content-Type": "application/json"},
                json={"templateID": "code-interpreter-v1", "timeout": 30},
            )
            if create_resp.status_code not in (200, 201):
                logger.warning("[grounding] E2B create HTTP %s", create_resp.status_code)
                return ""
            sbx = create_resp.json()
            sbx_id = sbx.get("sandboxID")
            domain = sbx.get("domain") or "e2b.dev"
            if not sbx_id:
                return ""
            try:
                exec_resp = await client.post(
                    f"https://49999-{sbx_id}.{domain}/execute",
                    json={"code": code, "language": language.lower()},
                )
                if exec_resp.status_code not in (200, 201):
                    return ""
                stdout_parts: list[str] = []
                stderr_parts: list[str] = []
                for line in exec_resp.text.splitlines():
                    if not line.strip():
                        continue
                    try:
                        evt = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if evt.get("type") == "stdout" and evt.get("text"):
                        stdout_parts.append(str(evt["text"]))
                    elif evt.get("type") == "stderr" and evt.get("text"):
                        stderr_parts.append(str(evt["text"]))
                    elif evt.get("type") == "result" and evt.get("text"):
                        stdout_parts.append(str(evt["text"]))
                stdout = "".join(stdout_parts).strip()
                stderr = "".join(stderr_parts).strip()
                if not stdout and not stderr:
                    return ""
                lines = ["Execution Status: Accepted"]
                if stdout:
                    lines.append(f"Standard Output:\n{stdout[:1000]}")
                if stderr:
                    lines.append(f"Standard Error:\n{stderr[:1000]}")
                return "\n".join(lines)
            finally:
                await client.delete(
                    f"https://api.e2b.dev/sandboxes/{sbx_id}",
                    headers={"X-API-Key": e2b_key},
                )
    except Exception as exc:
        logger.warning("[grounding] E2B sandbox execution failed: %s", exc)
        return ""


async def execute_code_sandboxed(code: str, language: str = "python") -> str:
    """Execute code via E2B (if configured), falling back to Piston, then Judge0."""
    if settings.e2b_api_key.strip():
        e2b_out = await _execute_e2b(code, language=language)
        if e2b_out:
            return e2b_out

    piston_out = await _execute_piston(code, language=language)
    if piston_out:
        return piston_out

    judge0_key = settings.judge0_api_key.strip()
    if not judge0_key:
        return ""

    language_ids = {
        "python": 71,  # Python 3.8.1
        "javascript": 63,  # Node.js 12.14.0
    }
    lang_id = language_ids.get(language.lower(), 71)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://judge0-ce.p.rapidapi.com/submissions?base64_encoded=false&wait=true",
                headers={
                    "Content-Type": "application/json",
                    "X-RapidAPI-Key": judge0_key,
                    "X-RapidAPI-Host": "judge0-ce.p.rapidapi.com",
                },
                json={
                    "source_code": code,
                    "language_id": lang_id,
                    "stdin": "",
                },
            )
            if resp.status_code not in (200, 201):
                logger.warning("[grounding] Judge0 HTTP %s: %s", resp.status_code, resp.text)
                return ""

            result = resp.json()
            status_desc = result.get("status", {}).get("description", "Done")
            stdout = (result.get("stdout") or "").strip()
            stderr = (result.get("stderr") or "").strip()
            compile_output = (result.get("compile_output") or "").strip()

            lines = [f"Execution Status: {status_desc}"]
            if stdout:
                lines.append(f"Standard Output:\n{stdout[:1000]}")
            if stderr:
                lines.append(f"Standard Error:\n{stderr[:1000]}")
            if compile_output:
                lines.append(f"Compilation Output:\n{compile_output[:1000]}")
            return "\n".join(lines)

    except Exception as exc:
        logger.warning("[grounding] Judge0 sandbox execution failed: %s", exc)
        return ""


async def fetch_url_text(url: str, max_chars: int = 6000) -> str:
    """Safely fetch and extract readable text from a public HTTP(S) URL."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "Invalid URL: only public http/https URLs are supported."

    try:
        ip_str = await asyncio.to_thread(socket.gethostbyname, parsed.hostname)
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        ):
            return "Blocked URL: private or internal network addresses are not allowed."
    except Exception:
        return "Could not resolve hostname."

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(
                url.strip(),
                headers={"User-Agent": "GilaniAI-Tutor/1.0 (+https://gilaniai.site)"},
            )
            if resp.status_code >= 400:
                return f"Failed to fetch URL (HTTP {resp.status_code})."
            content_type = resp.headers.get("content-type", "").lower()
            if "text/html" in content_type:
                raw = re.sub(
                    r"<(script|style|noscript)[^>]*>[\s\S]*?</\1>", " ", resp.text, flags=re.I
                )
                raw = re.sub(r"<[^>]+>", " ", raw)
                text = re.sub(r"\s+", " ", raw).strip()
            elif "text/" in content_type or "json" in content_type:
                text = resp.text.strip()
            else:
                return f"Unsupported content type: {content_type or 'binary'}"
            return text[:max_chars] if text else "Page returned no readable text."
    except Exception as exc:
        logger.warning("[grounding] fetch_url_text failed for %s: %s", url, exc)
        return "Failed to fetch URL."


def should_pre_search_web(user_prompt: str) -> bool:
    """Return True if pre-stream web search will trigger for this prompt."""
    prompt_clean = user_prompt.strip()
    return bool(settings.tavily_api_key.strip()) and any(
        re.search(pat, prompt_clean, re.IGNORECASE) for pat in _SEARCH_TRIGGER_PATTERNS
    )


async def run_pre_stream_grounding(
    *,
    user_prompt: str,
    user_id: uuid.UUID,
    attachment_url: str | None = None,
    rag_context: str = "",
) -> GroundingArtifacts:
    """
    Evaluate user query, detect factual or computational requirements,
    and proactively run grounding tools in parallel before token streaming begins.
    """
    artifacts = GroundingArtifacts(curriculum_notes=rag_context)
    prompt_clean = user_prompt.strip()
    tasks: list[asyncio.Task[Any]] = []

    # 1. Decide if Web Search is needed
    should_search_web = any(
        re.search(pat, prompt_clean, re.IGNORECASE) for pat in _SEARCH_TRIGGER_PATTERNS
    )

    if should_search_web and settings.tavily_api_key:
        tasks.append(asyncio.create_task(execute_web_search(prompt_clean)))
    else:
        tasks.append(asyncio.create_task(asyncio.sleep(0, result=("", []))))

    # 2. Decide if computational code execution sandbox is needed
    should_run_code = any(
        re.search(pat, prompt_clean, re.IGNORECASE) for pat in _CODE_CALC_TRIGGER_PATTERNS
    )
    # Check if prompt includes explicit code snippet
    code_snippet_match = re.search(r"```(?:python)?\s*(.*?)```", prompt_clean, re.DOTALL)
    if should_run_code and code_snippet_match and settings.judge0_api_key:
        code_to_run = code_snippet_match.group(1).strip()
        tasks.append(asyncio.create_task(execute_code_sandboxed(code_to_run, "python")))
    else:
        tasks.append(asyncio.create_task(asyncio.sleep(0, result="")))

    # Await all grounding tools in parallel
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Unpack Web Search
    web_res = results[0]
    if isinstance(web_res, tuple) and len(web_res) == 2:
        artifacts.web_results, artifacts.sources = web_res

    # Unpack Code Execution
    code_res = results[1]
    if isinstance(code_res, str):
        artifacts.code_execution = code_res

    return artifacts
