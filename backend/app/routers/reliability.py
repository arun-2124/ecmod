"""API routes for Session Reliability Watchdog (SRI) and Adaptive Scan-Pacing."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from app.db import get_connection
from app.models.reliability import (
    PacingRecommendationResponse,
    ReliabilityTelemetryCreate,
    ReliabilityWindowResponse,
    SessionReliabilitySummary,
)
from app.services.pacing_optimizer import compute_pacing_recommendation
from app.services.reliability_monitor import get_session_reliability, record_reliability_window

router = APIRouter(prefix="/api/sessions", tags=["Reliability & Adaptive Pacing"])


@router.post(
    "/{session_id}/telemetry",
    response_model=ReliabilityWindowResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_session_telemetry(
    request: Request,
    session_id: str,
    payload: ReliabilityTelemetryCreate,
) -> ReliabilityWindowResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return record_reliability_window(conn, session_id, payload)
    finally:
        conn.close()


@router.get("/{session_id}/reliability", response_model=SessionReliabilitySummary)
def get_reliability_summary(request: Request, session_id: str) -> SessionReliabilitySummary:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_session_reliability(conn, session_id)
    finally:
        conn.close()


@router.get("/{session_id}/pacing-recommendation", response_model=PacingRecommendationResponse)
def get_pacing_recommendation(request: Request, session_id: str) -> PacingRecommendationResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return compute_pacing_recommendation(conn, session_id)
    finally:
        conn.close()
