"""Health and system metadata route."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.db import get_connection, utc_now_iso
from app.models.common import DetectorMode, GestureType, InputModality

router = APIRouter(prefix="/api", tags=["Health & System"])


@router.get("/health")
def get_health(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    db_ok = False
    phrase_count = 0
    canonical_trace_count = 0
    conn = get_connection(settings.db_path)
    try:
        conn.execute("SELECT 1").fetchone()
        phrase_count = int(conn.execute("SELECT COUNT(*) FROM phrase_catalogue WHERE is_active = 1").fetchone()[0])
        canonical_trace_count = int(
            conn.execute("SELECT COUNT(*) FROM signal_traces WHERE is_canonical = 1").fetchone()[0]
        )
        db_ok = True
    finally:
        conn.close()

    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "env": settings.env,
        "database": "connected" if db_ok else "error",
        "active_phrases": phrase_count,
        "canonical_traces": canonical_trace_count,
        "detector_modes": [m.value for m in DetectorMode],
        "gesture_types": [g.value for g in GestureType],
        "input_modalities": [m.value for m in InputModality],
        "privacy_mode": "zero_video_zero_pii_zero_drafts",
        "timestamp": utc_now_iso(),
    }
