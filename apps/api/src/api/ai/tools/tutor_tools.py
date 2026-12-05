"""
Callable tool registry for the GilaniAI tutor agent loop.

Exposes the exact tools referenced by the Tutor system prompt:
  - searchWeb: live web verification via Tavily (enabled when TAVILY_API_KEY is set)
  - evaluateCode: sandboxed Python/JS execution via Judge0 (enabled when JUDGE0_API_KEY is set)
  - searchCurriculumNotes: pgvector RAG retrieval over the student's uploaded notes
"""

from __future__ import annotations

import uuid
from typing import Any

from api.ai.base import ToolDefinition
from api.ai.tools.grounding import execute_code_sandboxed, execute_web_search
from api.core.config import settings
from api.services.knowledge_service import KnowledgeService


def build_tutor_tools(
    *,
    user_id: uuid.UUID,
    knowledge_svc: KnowledgeService,
) -> dict[str, ToolDefinition]:
    """Build the per-request callable tool map bound to the authenticated student."""
    tools: dict[str, ToolDefinition] = {}

    async def _search_curriculum_notes(query: str, limit: int = 5) -> dict[str, Any]:
        rag = await knowledge_svc.retrieve_context(
            user_id=user_id,
            query=query,
            limit=max(1, min(limit, 10)),
        )
        return {
            "found": bool(rag.chunks),
            "content": rag.formatted or "No matching curriculum notes found.",
            "chunkCount": len(rag.chunks),
        }

    tools["searchCurriculumNotes"] = ToolDefinition(
        name="searchCurriculumNotes",
        description=(
            "Search the student's uploaded curriculum notes and revision documents "
            "for relevant excerpts, formulas, or syllabus points."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query describing the topic or concept to look up.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum note chunks to return (1-10).",
                },
            },
            "required": ["query"],
        },
        handler=_search_curriculum_notes,
    )

    if settings.tavily_api_key.strip():

        async def _search_web(query: str, max_results: int = 5) -> dict[str, Any]:
            text, sources = await execute_web_search(
                query,
                max_results=max(1, min(max_results, 8)),
            )
            return {
                "content": text or "No verified web results returned.",
                "sources": sources,
            }

        tools["searchWeb"] = ToolDefinition(
            name="searchWeb",
            description=(
                "Search the live web for verified syllabus guidelines, KNEC/KICD/Cambridge "
                "details, dates, constants, statistics, or current references."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Targeted web search query.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum search results (1-8).",
                    },
                },
                "required": ["query"],
            },
            handler=_search_web,
        )

    if settings.judge0_api_key.strip():

        async def _evaluate_code(code: str, language: str = "python") -> dict[str, Any]:
            output = await execute_code_sandboxed(code, language=language)
            return {"output": output or "Execution returned no output."}

        tools["evaluateCode"] = ToolDefinition(
            name="evaluateCode",
            description=(
                "Execute Python or JavaScript code in a sandbox to compute exact mathematical "
                "answers or verify code snippets before explaining them."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Source code to run.",
                    },
                    "language": {
                        "type": "string",
                        "enum": ["python", "javascript"],
                        "description": "Runtime language ('python' or 'javascript').",
                    },
                },
                "required": ["code"],
            },
            handler=_evaluate_code,
        )

    return tools
