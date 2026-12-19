"""API routes for statistical calibration analysis and profile history."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.db import get_connection
from app.models.calibration import (
    CalibrationAnalyzeRequest,
    CalibrationAnalyzeResponse,
    CalibrationProfileResponse,
)
from app.services.calibration_engine import analyze_calibration, list_participant_profiles

router = APIRouter(prefix="/api/calibration", tags=["Calibration & Separability"])


@router.post("/analyze", response_model=CalibrationAnalyzeResponse)
def post_calibration_analyze(
    request: Request,
    payload: CalibrationAnalyzeRequest,
) -> CalibrationAnalyzeResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return analyze_calibration(conn, payload)
    finally:
        conn.close()


@router.get("/profiles/{participant_id}", response_model=list[CalibrationProfileResponse])
def get_participant_profiles(request: Request, participant_id: str) -> list[CalibrationProfileResponse]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return list_participant_profiles(conn, participant_id)
    finally:
        conn.close()
