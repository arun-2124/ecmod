"""API routes for Counterbalanced Evaluation Protocol management."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from app.db import get_connection
from app.models.protocol import ProtocolAssignRequest, ProtocolStatusResponse
from app.services.protocol_manager import assign_protocol, get_protocol_status

router = APIRouter(prefix="/api/protocols", tags=["Counterbalanced Protocols"])


@router.post("/assign", response_model=ProtocolStatusResponse, status_code=status.HTTP_201_CREATED)
def post_assign_protocol(request: Request, payload: ProtocolAssignRequest) -> ProtocolStatusResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return assign_protocol(conn, payload.participant_id)
    finally:
        conn.close()


@router.get("/{participant_id}", response_model=ProtocolStatusResponse)
def get_participant_protocol(request: Request, participant_id: str) -> ProtocolStatusResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return get_protocol_status(conn, participant_id)
    finally:
        conn.close()
