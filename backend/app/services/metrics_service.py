"""Pure statistical evaluation metrics and forensics aggregation service."""

from __future__ import annotations

import sqlite3
import statistics

from app.db import utc_now_iso
from app.models.common import DetectorMode, EventType, TrialStatus
from app.models.evaluation import (
    AggregateResultsResponse,
    ConditionMetrics,
    SessionResultsResponse,
)
from app.services.evaluation_service import get_session_or_404
from app.services.protocol_manager import get_protocol_balance_summary


def _compute_condition_metrics(
    conn: sqlite3.Connection,
    detector_mode: DetectorMode,
    session_ids: list[str],
    participant_count: int,
) -> ConditionMetrics:
    if not session_ids:
        return ConditionMetrics(
            detector_mode=detector_mode,
            participants=0,
            sessions=0,
            attempted_trials=0,
            completed_trials=0,
            successful_trials=0,
            failed_trials=0,
            aborted_trials=0,
            running_trials=0,
            exposure_minutes=0.0,
            intentional_attempts=0,
            intentional_misses=0,
            unintended_selections=0,
            unintended_actions_per_min=None,
            miss_rate_pct=None,
            task_success_pct=None,
            median_successful_time_ms=None,
            median_response_delay_ms=None,
            recovery_errors=0,
            boundary_errors=0,
            boundary_saves=0,
            speech_repair_count=0,
            pause_reason_breakdown={},
        )

    placeholders = ",".join("?" for _ in session_ids)
    trial_rows = conn.execute(
        f"SELECT * FROM trials WHERE session_id IN ({placeholders})",
        tuple(session_ids),
    ).fetchall()
    event_rows = conn.execute(
        f"SELECT * FROM events WHERE session_id IN ({placeholders})",
        tuple(session_ids),
    ).fetchall()

    # Index event counts per trial to reconcile event-driven logging without double-counting observer totals
    events_by_trial: dict[str | None, list[sqlite3.Row]] = {}
    for ev in event_rows:
        events_by_trial.setdefault(ev["trial_id"], []).append(ev)

    attempted = len(trial_rows)
    completed = sum(1 for t in trial_rows if t["status"] == TrialStatus.COMPLETED.value)
    failed = sum(1 for t in trial_rows if t["status"] == TrialStatus.FAILED.value)
    aborted = sum(1 for t in trial_rows if t["status"] == TrialStatus.ABORTED.value)
    running = sum(1 for t in trial_rows if t["status"] == TrialStatus.RUNNING.value)
    successful = sum(1 for t in trial_rows if t["task_success"] == 1)

    total_exposure_ms = 0
    total_attempts = 0
    total_misses = 0
    total_unintended = 0
    total_recovery_errors = 0
    total_boundary_errors = 0
    total_boundary_saves = 0
    total_speech_repairs = 0
    successful_durations: list[int] = []

    for trl in trial_rows:
        tid = trl["trial_id"]
        t_events = events_by_trial.get(tid, [])

        dur = trl["task_duration_ms"]
        if dur is None and trl["client_end_elapsed_ms"] is not None:
            dur = int(trl["client_end_elapsed_ms"]) - int(trl["client_start_elapsed_ms"])
        if dur is not None and dur > 0:
            total_exposure_ms += int(dur)
            if trl["task_success"] == 1:
                successful_durations.append(int(dur))

        ev_attempts = sum(1 for e in t_events if e["event_type"] == EventType.INTENTIONAL_ATTEMPT.value)
        ev_misses = sum(1 for e in t_events if e["event_type"] == EventType.INTENTIONAL_MISSED.value)
        ev_unintended = sum(1 for e in t_events if e["event_type"] == EventType.SELECTION_UNINTENDED.value)
        ev_b_err = sum(1 for e in t_events if e["event_type"] == EventType.BOUNDARY_WRONG_TILE.value)
        ev_b_save = sum(1 for e in t_events if e["event_type"] == EventType.BOUNDARY_AMBIGUITY_GUARDED.value)
        ev_repairs = sum(1 for e in t_events if e["event_type"] == EventType.SPEECH_REPAIR_TRIGGERED.value)

        total_attempts += max(int(trl["intentional_attempts"]), ev_attempts)
        total_misses += max(int(trl["intentional_misses"]), ev_misses)
        total_unintended += max(int(trl["unintended_selections"]), ev_unintended)
        total_recovery_errors += int(trl["recovery_errors"])
        total_boundary_errors += max(int(trl["boundary_errors"]), ev_b_err)
        total_boundary_saves += max(int(trl["boundary_saves"]), ev_b_save)
        total_speech_repairs += max(int(trl["speech_repair_count"]), ev_repairs)

    # Also include session-level events not attached to a trial (trial_id IS NULL)
    orphan_events = events_by_trial.get(None, [])
    total_unintended += sum(1 for e in orphan_events if e["event_type"] == EventType.SELECTION_UNINTENDED.value)
    total_speech_repairs += sum(1 for e in orphan_events if e["event_type"] == EventType.SPEECH_REPAIR_TRIGGERED.value)

    response_delays = [
        int(e["onset_to_accept_ms"])
        for e in event_rows
        if e["event_type"] == EventType.SELECTION_ACCEPTED.value and e["onset_to_accept_ms"] is not None
    ]

    pause_reasons: dict[str, int] = {}
    for ev in event_rows:
        if ev["event_type"] == EventType.SCAN_PAUSED.value:
            reason = ev["reason_code"] or "UNKNOWN"
            pause_reasons[reason] = pause_reasons.get(reason, 0) + 1

    exposure_minutes = round(total_exposure_ms / 60000.0, 4)
    unintended_per_min = (
        round(total_unintended / exposure_minutes, 4) if exposure_minutes > 0.0 else None
    )
    miss_rate_pct = (
        round((100.0 * total_misses) / total_attempts, 2) if total_attempts > 0 else None
    )
    task_success_pct = (
        round((100.0 * successful) / attempted, 2) if attempted > 0 else None
    )
    median_success_ms = (
        round(float(statistics.median(successful_durations)), 2) if successful_durations else None
    )
    median_delay_ms = (
        round(float(statistics.median(response_delays)), 2) if response_delays else None
    )

    return ConditionMetrics(
        detector_mode=detector_mode,
        participants=participant_count,
        sessions=len(session_ids),
        attempted_trials=attempted,
        completed_trials=completed,
        successful_trials=successful,
        failed_trials=failed,
        aborted_trials=aborted,
        running_trials=running,
        exposure_minutes=exposure_minutes,
        intentional_attempts=total_attempts,
        intentional_misses=total_misses,
        unintended_selections=total_unintended,
        unintended_actions_per_min=unintended_per_min,
        miss_rate_pct=miss_rate_pct,
        task_success_pct=task_success_pct,
        median_successful_time_ms=median_success_ms,
        median_response_delay_ms=median_delay_ms,
        recovery_errors=total_recovery_errors,
        boundary_errors=total_boundary_errors,
        boundary_saves=total_boundary_saves,
        speech_repair_count=total_speech_repairs,
        pause_reason_breakdown=pause_reasons,
    )


def get_aggregate_results(
    conn: sqlite3.Connection,
    mode: str = "all",
    include_synthetic: bool = False,
) -> AggregateResultsResponse:
    if mode.lower() == "all":
        modes = [DetectorMode.FIXED, DetectorMode.CALIBRATED, DetectorMode.CALIBRATED_RECOVERY]
    else:
        modes = [DetectorMode(mode.upper())]

    conditions: list[ConditionMetrics] = []
    for m in modes:
        if include_synthetic:
            rows = conn.execute(
                "SELECT session_id, participant_id FROM sessions WHERE detector_mode = ?",
                (m.value,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT session_id, participant_id FROM sessions WHERE detector_mode = ? AND is_synthetic = 0",
                (m.value,),
            ).fetchall()
        session_ids = [r["session_id"] for r in rows]
        participant_count = len({r["participant_id"] for r in rows})
        conditions.append(_compute_condition_metrics(conn, m, session_ids, participant_count))

    return AggregateResultsResponse(
        include_synthetic=include_synthetic,
        mode_filter=mode,
        generated_at=utc_now_iso(),
        conditions=conditions,
        protocol_balance=get_protocol_balance_summary(conn),
    )


def get_session_results(conn: sqlite3.Connection, session_id: str) -> SessionResultsResponse:
    session = get_session_or_404(conn, session_id)
    metrics = _compute_condition_metrics(conn, session.detector_mode, [session_id], 1)

    ev_rows = conn.execute(
        "SELECT event_type, COUNT(*) AS cnt FROM events WHERE session_id = ? GROUP BY event_type",
        (session_id,),
    ).fetchall()
    event_counts = {r["event_type"]: int(r["cnt"]) for r in ev_rows}

    aborted_holds = event_counts.get(EventType.HOLD_ABORTED.value, 0)
    draft_undos = event_counts.get(EventType.DRAFT_UNDO.value, 0)
    exp = metrics.exposure_minutes
    aborted_per_min = round(aborted_holds / exp, 4) if exp > 0.0 else None
    undos_per_min = round(draft_undos / exp, 4) if exp > 0.0 else None

    return SessionResultsResponse(
        session=session,
        metrics=metrics,
        event_counts=event_counts,
        aborted_holds_per_min=aborted_per_min,
        draft_undos_per_min=undos_per_min,
    )
