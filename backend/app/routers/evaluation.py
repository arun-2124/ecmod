"""API routes for evaluation sessions, trials, batched events, and results."""

from __future__ import annotations

from typing import Literal
from fastapi import APIRouter, Depends, Query, Request, status

from app.db import get_connection
from app.models.evaluation import (
    AggregateResultsResponse,
    EventBatchRequest,
    EventBatchResponse,
    SessionCreate,
    SessionResponse,
    SessionResultsResponse,
    SessionUpdate,
    TrialCreate,
    TrialResponse,
    TrialUpdate,
)
from app.security import require_admin_if_enabled
from app.services.evaluation_service import (
    create_session,
    create_trial,
    ingest_event_batch,
    update_session,
    update_trial,
)
from app.services.metrics_service import get_aggregate_results, get_session_results

router = APIRouter(prefix="/api", tags=["Evaluation & Metrics"])


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def post_session(request: Request, payload: SessionCreate) -> SessionResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return create_session(conn, payload)
    finally:
        conn.close()


@router.patch("/sessions/{session_id}", response_model=SessionResponse)
def patch_session(request: Request, session_id: str, payload: SessionUpdate) -> SessionResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return update_session(conn, session_id, payload)
    finally:
        conn.close()


@router.post(
    "/sessions/{session_id}/trials",
    response_model=TrialResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_trial(request: Request, session_id: str, payload: TrialCreate) -> TrialResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return create_trial(conn, session_id, payload)
    finally:
        conn.close()


@router.patch("/trials/{trial_id}", response_model=TrialResponse)
def patch_trial(request: Request, trial_id: str, payload: TrialUpdate) -> TrialResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return update_trial(conn, trial_id, payload)
    finally:
        conn.close()


@router.post("/sessions/{session_id}/events", response_model=EventBatchResponse)
def post_events(request: Request, session_id: str, payload: EventBatchRequest) -> EventBatchResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return ingest_event_batch(conn, session_id, payload)
    finally:
        conn.close()


@router.get(
    "/results",
    response_model=AggregateResultsResponse,
    dependencies=[Depends(require_admin_if_enabled)],
)
def get_results(
    request: Request,
    mode: Literal["all", "FIXED", "CALIBRATED", "CALIBRATED_RECOVERY"] = Query(default="all"),
    include_synthetic: bool = Query(default=False),
) -> AggregateResultsResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_aggregate_results(conn, mode=mode, include_synthetic=include_synthetic)
    finally:
        conn.close()


@router.get(
    "/sessions/{session_id}/results",
    response_model=SessionResultsResponse,
    dependencies=[Depends(require_admin_if_enabled)],
)
def get_single_session_results(request: Request, session_id: str) -> SessionResultsResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_session_results(conn, session_id)
    finally:
        conn.close()
