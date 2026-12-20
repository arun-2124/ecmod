"""API routes for Oculatch's adaptive A-Z daily word & phrase priority database."""

from __future__ import annotations

from typing import Literal
from fastapi import APIRouter, Path as PathParam, Query, Request

from app.db import get_connection
from app.models.lexicon import (
    LexiconLearnSequenceRequest,
    LexiconLearnSequenceResponse,
    LexiconSelectRequest,
    LexiconSelectResponse,
    LexiconStatsResponse,
    LexiconSuggestResponse,
    NextWordResponse,
)
from app.services.lexicon_service import (
    get_lexicon_stats,
    learn_sequence,
    record_selection,
    suggest_by_prefix,
    suggest_next_words,
)

router = APIRouter(prefix="/api/lexicon", tags=["Adaptive A-Z Lexicon & Word Prediction"])


@router.get("/suggest", response_model=LexiconSuggestResponse)
def get_lexicon_suggestions(
    request: Request,
    prefix: str = Query(default="", max_length=60, description="Alphabet letter or prefix, e.g. 'A', 'ap', 'open'"),
    limit: int = Query(default=4, ge=1, le=12, description="Number of top prioritized suggestions (default 4)"),
    lang: Literal["en", "ta"] = Query(default="en"),
    prev_word: str | None = Query(default=None, max_length=60, description="Previous selected word for word-by-word context"),
    participant_id: str | None = Query(default=None, max_length=48, description="Optional anonymous participant_id for personal priority"),
) -> LexiconSuggestResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return suggest_by_prefix(
            conn,
            prefix=prefix,
            limit=limit,
            lang=lang,
            prev_word=prev_word,
            participant_id=participant_id,
        )
    finally:
        conn.close()


@router.get("/alphabet/{letter}", response_model=LexiconSuggestResponse)
def get_alphabet_top_words(
    request: Request,
    letter: str = PathParam(..., min_length=1, max_length=2, description="Single alphabet letter A-Z"),
    limit: int = Query(default=4, ge=1, le=12),
    lang: Literal["en", "ta"] = Query(default="en"),
    prev_word: str | None = Query(default=None, max_length=60),
    participant_id: str | None = Query(default=None, max_length=48),
) -> LexiconSuggestResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return suggest_by_prefix(
            conn,
            prefix=letter,
            limit=limit,
            lang=lang,
            prev_word=prev_word,
            participant_id=participant_id,
        )
    finally:
        conn.close()


@router.get("/next-word", response_model=NextWordResponse)
def get_next_word_predictions(
    request: Request,
    prev_word: str = Query(..., min_length=1, max_length=60, description="Last selected word, e.g. 'open' or 'need'"),
    prefix: str | None = Query(default=None, max_length=60, description="Optional starting letter for next word, e.g. 'a'"),
    limit: int = Query(default=4, ge=1, le=12),
    lang: Literal["en", "ta"] = Query(default="en"),
    participant_id: str | None = Query(default=None, max_length=48),
) -> NextWordResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return suggest_next_words(
            conn,
            prev_word=prev_word,
            prefix=prefix,
            limit=limit,
            lang=lang,
            participant_id=participant_id,
        )
    finally:
        conn.close()


@router.post("/select", response_model=LexiconSelectResponse)
def post_lexicon_select(request: Request, payload: LexiconSelectRequest) -> LexiconSelectResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return record_selection(conn, payload)
    finally:
        conn.close()


@router.post("/learn", response_model=LexiconLearnSequenceResponse)
def post_lexicon_learn(request: Request, payload: LexiconLearnSequenceRequest) -> LexiconLearnSequenceResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return learn_sequence(conn, payload)
    finally:
        conn.close()


@router.get("/stats", response_model=LexiconStatsResponse)
def get_stats(
    request: Request,
    lang: Literal["en", "ta"] = Query(default="en"),
) -> LexiconStatsResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_lexicon_stats(conn, lang=lang)
    finally:
        conn.close()
