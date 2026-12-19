"""Session Reliability Watchdog (SRI) and baseline drift monitoring service."""

from __future__ import annotations

import sqlite3
import statistics
import uuid

from app.db import transaction, utc_now_iso
from app.errors import NotFoundError
from app.models.common import ReliabilityStatus
from app.models.reliability import (
    ReliabilityTelemetryCreate,
    ReliabilityWindowResponse,
    SessionReliabilitySummary,
)


def _compute_sri_score(payload: ReliabilityTelemetryCreate) -> float:
    q_vis = payload.mean_visual_quality
    q_fps = 1.0 - payload.dropped_frame_ratio
    glare = payload.glare_ratio if payload.glare_ratio is not None else 0.0
    q_glare = max(0.0, 1.0 - (glare / 0.5))
    q_holds = max(0.0, 1.0 - (payload.aborted_holds / 5.0))
    raw = 100.0 * (0.45 * q_vis + 0.25 * q_fps + 0.15 * q_glare + 0.15 * q_holds)
    return round(max(0.0, min(100.0, raw)), 2)


def _advisory_for_status(status: ReliabilityStatus, drift_pct: float | None, sri: float) -> str:
    if status == ReliabilityStatus.SWITCH_MODALITY:
        return (
            f"Visual tracking reliability dropped sharply (SRI={sri:.1f}). "
            "Pause vision input and switch to Eyebrow Raise or Keyboard/External Switch."
        )
    if status == ReliabilityStatus.RECALIBRATION_RECOMMENDED:
        drift_str = f"{drift_pct:.1f}% baseline drift" if drift_pct is not None else f"sustained low SRI ({sri:.1f})"
        return f"Significant signal drift detected ({drift_str}). Pause and run explicit recalibration."
    if status == ReliabilityStatus.ADVISORY:
        return f"Minor signal degradation detected (SRI={sri:.1f}). Check lighting, glare, and camera posture."
    return f"Tracking signal is stable relative to the calibrated reference (SRI={sri:.1f})."


def record_reliability_window(
    conn: sqlite3.Connection,
    session_id: str,
    payload: ReliabilityTelemetryCreate,
) -> ReliabilityWindowResponse:
    session_row = conn.execute(
        "SELECT session_id, profile_id FROM sessions WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    if not session_row:
        raise NotFoundError(f"Session '{session_id}' not found.")

    baseline_ref: float | None = None
    if session_row["profile_id"]:
        prof_row = conn.execute(
            "SELECT baseline_neutral_median FROM calibration_profiles WHERE profile_id = ?",
            (session_row["profile_id"],),
        ).fetchone()
        if prof_row:
            baseline_ref = float(prof_row["baseline_neutral_median"])

    drift_pct: float | None = None
    if baseline_ref is not None and payload.median_neutral_ear is not None:
        drift_pct = round(
            (abs(payload.median_neutral_ear - baseline_ref) / max(baseline_ref, 0.05)) * 100.0,
            2,
        )

    sri_score = _compute_sri_score(payload)

    # Check prior consecutive low-quality windows to apply hysteresis before prompting recalibration
    prior_rows = conn.execute(
        """
        SELECT sri_score FROM reliability_windows
        WHERE session_id = ?
        ORDER BY client_start_ms DESC
        LIMIT 2
        """,
        (session_id,),
    ).fetchall()
    prior_low = sum(1 for r in prior_rows if float(r["sri_score"]) < 60.0)

    if sri_score < 40.0 or payload.mean_visual_quality < 0.35:
        status = ReliabilityStatus.SWITCH_MODALITY
    elif (drift_pct is not None and drift_pct > 20.0) or (sri_score < 60.0 and prior_low >= 2):
        status = ReliabilityStatus.RECALIBRATION_RECOMMENDED
    elif (drift_pct is not None and drift_pct >= 10.0) or sri_score < 78.0 or payload.aborted_holds >= 2:
        status = ReliabilityStatus.ADVISORY
    else:
        status = ReliabilityStatus.STABLE

    window_id = payload.window_id or f"win_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    with transaction(conn):
        conn.execute(
            """
            INSERT INTO reliability_windows (
                window_id, session_id, client_start_ms, client_end_ms,
                median_neutral_ear, mean_visual_quality, mean_luma, glare_ratio,
                dropped_frame_ratio, aborted_holds, baseline_drift_pct,
                sri_score, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                window_id,
                session_id,
                payload.client_start_ms,
                payload.client_end_ms,
                payload.median_neutral_ear,
                payload.mean_visual_quality,
                payload.mean_luma,
                payload.glare_ratio,
                payload.dropped_frame_ratio,
                payload.aborted_holds,
                drift_pct,
                sri_score,
                status.value,
                now,
            ),
        )

    return ReliabilityWindowResponse(
        window_id=window_id,
        session_id=session_id,
        client_start_ms=payload.client_start_ms,
        client_end_ms=payload.client_end_ms,
        median_neutral_ear=payload.median_neutral_ear,
        mean_visual_quality=payload.mean_visual_quality,
        mean_luma=payload.mean_luma,
        glare_ratio=payload.glare_ratio,
        dropped_frame_ratio=payload.dropped_frame_ratio,
        aborted_holds=payload.aborted_holds,
        baseline_drift_pct=drift_pct,
        sri_score=sri_score,
        status=status,
        advisory_message=_advisory_for_status(status, drift_pct, sri_score),
        created_at=now,
    )


def get_session_reliability(conn: sqlite3.Connection, session_id: str) -> SessionReliabilitySummary:
    session_row = conn.execute("SELECT session_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not session_row:
        raise NotFoundError(f"Session '{session_id}' not found.")

    rows = conn.execute(
        "SELECT * FROM reliability_windows WHERE session_id = ? ORDER BY client_start_ms ASC",
        (session_id,),
    ).fetchall()

    windows: list[ReliabilityWindowResponse] = []
    for r in rows:
        st = ReliabilityStatus(r["status"])
        drift = float(r["baseline_drift_pct"]) if r["baseline_drift_pct"] is not None else None
        sri = float(r["sri_score"])
        windows.append(
            ReliabilityWindowResponse(
                window_id=r["window_id"],
                session_id=r["session_id"],
                client_start_ms=int(r["client_start_ms"]),
                client_end_ms=int(r["client_end_ms"]),
                median_neutral_ear=float(r["median_neutral_ear"]) if r["median_neutral_ear"] is not None else None,
                mean_visual_quality=float(r["mean_visual_quality"]),
                mean_luma=float(r["mean_luma"]) if r["mean_luma"] is not None else None,
                glare_ratio=float(r["glare_ratio"]) if r["glare_ratio"] is not None else None,
                dropped_frame_ratio=float(r["dropped_frame_ratio"]),
                aborted_holds=int(r["aborted_holds"]),
                baseline_drift_pct=drift,
                sri_score=sri,
                status=st,
                advisory_message=_advisory_for_status(st, drift, sri),
                created_at=r["created_at"],
            )
        )

    if not windows:
        return SessionReliabilitySummary(
            session_id=session_id,
            window_count=0,
            latest_sri_score=None,
            mean_sri_score=None,
            max_baseline_drift_pct=None,
            current_status=ReliabilityStatus.STABLE,
            consecutive_low_quality_windows=0,
            windows=[],
        )

    sri_vals = [w.sri_score for w in windows]
    drift_vals = [w.baseline_drift_pct for w in windows if w.baseline_drift_pct is not None]
    consecutive_low = 0
    for w in reversed(windows):
        if w.sri_score < 60.0:
            consecutive_low += 1
        else:
            break

    return SessionReliabilitySummary(
        session_id=session_id,
        window_count=len(windows),
        latest_sri_score=windows[-1].sri_score,
        mean_sri_score=round(statistics.fmean(sri_vals), 2),
        max_baseline_drift_pct=max(drift_vals) if drift_vals else None,
        current_status=windows[-1].status,
        consecutive_low_quality_windows=consecutive_low,
        windows=windows,
    )
