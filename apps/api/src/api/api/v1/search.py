"""
Search API router for GilaniAI.
Exposes GET /v1/search for searching messages, threads, notes, quizzes, and plans
by keyword, subject, and curriculum with strict user isolation.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.schemas.search import SearchResponse
from api.services.search_service import SearchService

router = APIRouter(
    prefix="/search",
    tags=["search"],
)


@router.get(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search user threads, messages, notes, quizzes, and study plans",
)
async def search_content(
    q: str | None = Query(default=None, max_length=200, description="Keyword search query"),
    subject: str | None = Query(default=None, max_length=64, description="Filter by subject"),
    curriculum: str | None = Query(default=None, max_length=32, description="Filter by curriculum"),
    scope: str = Query(
        default="all",
        pattern="^(all|threads|messages|notes|quizzes|plans)$",
        description="Search domain scope",
    ),
    limit: int = Query(default=20, ge=1, le=100, description="Max results per domain"),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> Any:
    service = SearchService(session=db)
    return await service.search(
        user_id=principal.user_id,
        q=q,
        subject=subject,
        curriculum=curriculum,
        scope=scope,
        limit=limit,
    )
