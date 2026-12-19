"""API routes for anonymous signal trace storage and 3-detector fault-injection replay."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from app.db import get_connection
from app.models.replay import (
    SimulateRequest,
    SimulateResponse,
    TraceCreateRequest,
    TraceDetail,
    TraceSummary,
)
from app.services.replay_service import (
    create_trace,
    get_trace_detail,
    list_traces,
    simulate_replay,
)

router = APIRouter(prefix="/api/replay", tags=["3-Detector Replay & Fault-Injection Lab"])


@router.get("/traces", response_model=list[TraceSummary])
def get_traces(request: Request) -> list[TraceSummary]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return list_traces(conn)
    finally:
        conn.close()


@router.get("/traces/{trace_id}", response_model=TraceDetail)
def get_trace(request: Request, trace_id: str) -> TraceDetail:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_trace_detail(conn, trace_id)
    finally:
        conn.close()


@router.post("/traces", response_model=TraceSummary, status_code=status.HTTP_201_CREATED)
def post_trace(request: Request, payload: TraceCreateRequest) -> TraceSummary:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return create_trace(conn, payload)
    finally:
        conn.close()


@router.post("/simulate", response_model=SimulateResponse)
def post_simulate(request: Request, payload: SimulateRequest) -> SimulateResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return simulate_replay(conn, payload)
    finally:
        conn.close()
