"""Evidence-based, user-approved scan-pacing optimizer (strictly non-clinical)."""

from __future__ import annotations

import math
import sqlite3

from app.errors import NotFoundError
from app.models.common import EventType
from app.models.reliability import PacingRecommendationResponse


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    w = pos - lo
    return sorted_vals[lo] * (1.0 - w) + sorted_vals[hi] * w


def compute_pacing_recommendation(
    conn: sqlite3.Connection,
    session_id: str,
) -> PacingRecommendationResponse:
    """Suggest scan-speed or rest-pause adjustments strictly from objective interaction counters."""
    ses = conn.execute(
        "SELECT session_id, scan_interval_ms, profile_id FROM sessions WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    if not ses:
        raise NotFoundError(f"Session '{session_id}' not found.")

    current_scan_ms = int(ses["scan_interval_ms"])
    current_hold_ms = 650
    if ses["profile_id"]:
        prof = conn.execute(
            "SELECT hold_ms FROM calibration_profiles WHERE profile_id = ?",
            (ses["profile_id"],),
        ).fetchone()
        if prof:
            current_hold_ms = int(prof["hold_ms"])

    events = conn.execute(
        """
        SELECT event_type, client_elapsed_ms, onset_to_accept_ms
        FROM events
        WHERE session_id = ?
        ORDER BY client_elapsed_ms ASC
        """,
        (session_id,),
    ).fetchall()

    selections = [e for e in events if e["event_type"] == EventType.SELECTION_ACCEPTED.value]
    latencies = sorted(
        float(e["onset_to_accept_ms"]) for e in selections if e["onset_to_accept_ms"] is not None
    )
    p85_latency = round(_percentile(latencies, 85.0), 2) if latencies else None

    # Examine the most recent 60-second objective interaction window
    latest_ms = int(events[-1]["client_elapsed_ms"]) if events else 0
    window_start = max(0, latest_ms - 60000)
    recent_events = [e for e in events if int(e["client_elapsed_ms"]) >= window_start]

    recent_aborted = sum(1 for e in recent_events if e["event_type"] == EventType.HOLD_ABORTED.value)
    recent_undos = sum(1 for e in recent_events if e["event_type"] == EventType.DRAFT_UNDO.value)
    recent_wrong_tile = sum(1 for e in recent_events if e["event_type"] == EventType.BOUNDARY_WRONG_TILE.value)

    if recent_aborted >= 4 or (recent_aborted >= 3 and recent_undos >= 2):
        rec_scan = min(2400, current_scan_ms + 300)
        return PacingRecommendationResponse(
            session_id=session_id,
            current_scan_interval_ms=current_scan_ms,
            recommended_scan_interval_ms=rec_scan,
            current_hold_ms=current_hold_ms,
            action="PAUSE_FOR_REST",
            observed_selections=len(selections),
            p85_onset_to_accept_ms=p85_latency,
            recent_aborted_holds=recent_aborted,
            recent_draft_undos=recent_undos,
            recent_boundary_wrong_tiles=recent_wrong_tile,
            rationale=(
                f"Detected {recent_aborted} aborted holds and {recent_undos} undos in the last 60s. "
                f"Offer a manual pause or slower scan ({rec_scan} ms)."
            ),
        )

    if recent_wrong_tile >= 2 or recent_aborted >= 2 or recent_undos >= 3:
        rec_scan = min(2400, current_scan_ms + 200)
        return PacingRecommendationResponse(
            session_id=session_id,
            current_scan_interval_ms=current_scan_ms,
            recommended_scan_interval_ms=rec_scan,
            current_hold_ms=current_hold_ms,
            action="SLOW_DOWN_SCAN",
            observed_selections=len(selections),
            p85_onset_to_accept_ms=p85_latency,
            recent_aborted_holds=recent_aborted,
            recent_draft_undos=recent_undos,
            recent_boundary_wrong_tiles=recent_wrong_tile,
            rationale=(
                f"Elevated boundary errors ({recent_wrong_tile}) or retries ({recent_aborted} aborts, {recent_undos} undos). "
                f"Recommend increasing scan interval to {rec_scan} ms."
            ),
        )

    if (
        len(selections) >= 8
        and recent_aborted == 0
        and recent_undos == 0
        and recent_wrong_tile == 0
        and p85_latency is not None
        and current_scan_ms >= 1000
    ):
        # Koester-style ergonomic target: p85 hold + 350ms reaction margin
        target = int(max(800, min(2400, round((p85_latency + 350.0) / 50.0) * 50)))
        if target <= current_scan_ms - 150:
            rec_scan = max(800, current_scan_ms - 150)
            return PacingRecommendationResponse(
                session_id=session_id,
                current_scan_interval_ms=current_scan_ms,
                recommended_scan_interval_ms=rec_scan,
                current_hold_ms=current_hold_ms,
                action="OPTIONAL_SPEED_UP",
                observed_selections=len(selections),
                p85_onset_to_accept_ms=p85_latency,
                recent_aborted_holds=recent_aborted,
                recent_draft_undos=recent_undos,
                recent_boundary_wrong_tiles=recent_wrong_tile,
                rationale=(
                    f"{len(selections)} clean selections with zero recent undos/aborts (p85 hold={p85_latency:.0f} ms). "
                    f"User may optionally speed up scanning to {rec_scan} ms."
                ),
            )

    return PacingRecommendationResponse(
        session_id=session_id,
        current_scan_interval_ms=current_scan_ms,
        recommended_scan_interval_ms=current_scan_ms,
        current_hold_ms=current_hold_ms,
        action="KEEP_CURRENT",
        observed_selections=len(selections),
        p85_onset_to_accept_ms=p85_latency,
        recent_aborted_holds=recent_aborted,
        recent_draft_undos=recent_undos,
        recent_boundary_wrong_tiles=recent_wrong_tile,
        rationale="Current scan interval matches observed interaction rhythm.",
    )
