"""API routes for bilingual English/Tamil phrases and the Tamil Uyir-Mei scanning matrix."""

from __future__ import annotations

from typing import Literal
from fastapi import APIRouter, Depends, Query, Request, status

from app.db import get_connection
from app.models.language import (
    PhraseCreate,
    PhraseItem,
    PhraseListResponse,
    PhraseUpdate,
    PhraseUsageResponse,
    TamilMatrixResponse,
)
from app.security import require_admin_if_enabled
from app.services.language_service import (
    create_phrase,
    delete_phrase,
    list_phrases,
    record_phrase_usage,
    update_phrase,
)
from app.services.tamil_matrix import build_tamil_uyir_mei_matrix

router = APIRouter(prefix="/api", tags=["Language & Bilingual AAC"])


@router.get("/phrases", response_model=PhraseListResponse)
def get_phrases(
    request: Request,
    lang: Literal["en", "ta", "both"] = Query(default="both"),
    category: str | None = Query(default=None),
    sort: Literal["default", "frequency"] = Query(default="default"),
    include_inactive: bool = Query(default=False),
) -> PhraseListResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return list_phrases(conn, lang=lang, category=category, sort=sort, include_inactive=include_inactive)
    finally:
        conn.close()


@router.post(
    "/phrases",
    response_model=PhraseItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_if_enabled)],
)
def post_phrase(request: Request, payload: PhraseCreate) -> PhraseItem:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return create_phrase(conn, payload)
    finally:
        conn.close()


@router.patch(
    "/phrases/{phrase_id}",
    response_model=PhraseItem,
    dependencies=[Depends(require_admin_if_enabled)],
)
def patch_phrase(request: Request, phrase_id: str, payload: PhraseUpdate) -> PhraseItem:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return update_phrase(conn, phrase_id, payload)
    finally:
        conn.close()


@router.delete(
    "/phrases/{phrase_id}",
    dependencies=[Depends(require_admin_if_enabled)],
)
def remove_phrase(request: Request, phrase_id: str, hard: bool = Query(default=False)) -> dict[str, object]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return delete_phrase(conn, phrase_id, hard=hard)
    finally:
        conn.close()


@router.post("/phrases/{phrase_id}/usage", response_model=PhraseUsageResponse)
def post_phrase_usage(request: Request, phrase_id: str) -> PhraseUsageResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return record_phrase_usage(conn, phrase_id)
    finally:
        conn.close()


@router.get("/tamil-matrix", response_model=TamilMatrixResponse)
def get_tamil_matrix() -> TamilMatrixResponse:
    return build_tamil_uyir_mei_matrix()
