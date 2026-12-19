"""Anonymous CSV export and SHA-256 verifiable Judge Audit Pack generator."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from typing import Any, Literal

from app.db import utc_now_iso
from app.models.common import DetectorMode
from app.models.replay import DetectorConfig, SimulateRequest
from app.services.metrics_service import get_aggregate_results
from app.services.replay_service import list_traces, simulate_replay


def export_csv_content(
    conn: sqlite3.Connection,
    scope: Literal["summary", "trials", "events"] = "trials",
    include_synthetic: bool = False,
) -> str:
    """Render strictly anonymous CSV data (never includes raw frames or personal drafts)."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    if scope == "summary":
        results = get_aggregate_results(conn, mode="all", include_synthetic=include_synthetic)
        writer.writerow(
            [
                "detector_mode",
                "participants",
                "sessions",
                "attempted_trials",
                "completed_trials",
                "successful_trials",
                "failed_trials",
                "aborted_trials",
                "running_trials",
                "exposure_minutes",
                "intentional_attempts",
                "intentional_misses",
                "unintended_selections",
                "unintended_actions_per_min",
                "miss_rate_pct",
                "task_success_pct",
                "median_successful_time_ms",
                "median_response_delay_ms",
                "recovery_errors",
                "boundary_errors",
                "boundary_saves",
                "speech_repair_count",
            ]
        )
        for c in results.conditions:
            writer.writerow(
                [
                    c.detector_mode.value,
                    c.participants,
                    c.sessions,
                    c.attempted_trials,
                    c.completed_trials,
                    c.successful_trials,
                    c.failed_trials,
                    c.aborted_trials,
                    c.running_trials,
                    c.exposure_minutes,
                    c.intentional_attempts,
                    c.intentional_misses,
                    c.unintended_selections,
                    "" if c.unintended_actions_per_min is None else c.unintended_actions_per_min,
                    "" if c.miss_rate_pct is None else c.miss_rate_pct,
                    "" if c.task_success_pct is None else c.task_success_pct,
                    "" if c.median_successful_time_ms is None else c.median_successful_time_ms,
                    "" if c.median_response_delay_ms is None else c.median_response_delay_ms,
                    c.recovery_errors,
                    c.boundary_errors,
                    c.boundary_saves,
                    c.speech_repair_count,
                ]
            )
        return buf.getvalue()

    synth_clause = "" if include_synthetic else "WHERE s.is_synthetic = 0"

    if scope == "trials":
        writer.writerow(
            [
                "trial_id",
                "session_id",
                "participant_id",
                "detector_mode",
                "gesture_type",
                "input_modality",
                "is_synthetic",
                "lighting_condition",
                "task_code",
                "condition_code",
                "status",
                "task_success",
                "task_duration_ms",
                "expected_action_count",
                "intentional_attempts",
                "intentional_misses",
                "unintended_selections",
                "recovery_errors",
                "boundary_errors",
                "boundary_saves",
                "speech_repair_count",
                "interruption_flag",
                "outcome_reason",
            ]
        )
        rows = conn.execute(
            f"""
            SELECT t.*, s.participant_id, s.detector_mode, s.gesture_type,
                   s.input_modality, s.is_synthetic, s.lighting_condition
            FROM trials t
            JOIN sessions s ON t.session_id = s.session_id
            {synth_clause}
            ORDER BY s.started_at ASC, t.created_at ASC
            """
        ).fetchall()
        for r in rows:
            writer.writerow(
                [
                    r["trial_id"],
                    r["session_id"],
                    r["participant_id"],
                    r["detector_mode"],
                    r["gesture_type"],
                    r["input_modality"],
                    int(r["is_synthetic"]),
                    r["lighting_condition"],
                    r["task_code"],
                    r["condition_code"],
                    r["status"],
                    "" if r["task_success"] is None else int(r["task_success"]),
                    "" if r["task_duration_ms"] is None else int(r["task_duration_ms"]),
                    int(r["expected_action_count"]),
                    int(r["intentional_attempts"]),
                    int(r["intentional_misses"]),
                    int(r["unintended_selections"]),
                    int(r["recovery_errors"]),
                    int(r["boundary_errors"]),
                    int(r["boundary_saves"]),
                    int(r["speech_repair_count"]),
                    int(r["interruption_flag"]),
                    r["outcome_reason"] or "",
                ]
            )
        return buf.getvalue()

    # scope == "events"
    writer.writerow(
        [
            "event_id",
            "session_id",
            "trial_id",
            "participant_id",
            "detector_mode",
            "is_synthetic",
            "client_elapsed_ms",
            "event_type",
            "detector_state",
            "reason_code",
            "onset_to_accept_ms",
            "boundary_offset_ms",
            "visual_quality",
        ]
    )
    rows = conn.execute(
        f"""
        SELECT e.*, s.participant_id, s.detector_mode, s.is_synthetic
        FROM events e
        JOIN sessions s ON e.session_id = s.session_id
        {synth_clause}
        ORDER BY s.started_at ASC, e.client_elapsed_ms ASC, e.event_id ASC
        """
    ).fetchall()
    for r in rows:
        writer.writerow(
            [
                r["event_id"],
                r["session_id"],
                r["trial_id"] or "",
                r["participant_id"],
                r["detector_mode"],
                int(r["is_synthetic"]),
                int(r["client_elapsed_ms"]),
                r["event_type"],
                r["detector_state"],
                r["reason_code"] or "",
                "" if r["onset_to_accept_ms"] is None else int(r["onset_to_accept_ms"]),
                "" if r["boundary_offset_ms"] is None else int(r["boundary_offset_ms"]),
                "" if r["visual_quality"] is None else float(r["visual_quality"]),
            ]
        )
    return buf.getvalue()


def build_judge_audit_pack(
    conn: sqlite3.Connection,
    include_synthetic: bool = False,
) -> dict[str, Any]:
    """Generate a reproducible evaluation & replay audit pack with SHA-256 integrity hash."""
    aggregate = get_aggregate_results(conn, mode="all", include_synthetic=include_synthetic)
    trials_csv = export_csv_content(conn, scope="trials", include_synthetic=include_synthetic)

    # Run canonical replay verification across all seeded canonical traces
    canonical_summaries = [t for t in list_traces(conn) if t.is_canonical]
    replay_benchmarks: list[dict[str, Any]] = []
    for trace in canonical_summaries:
        sim = simulate_replay(
            conn,
            SimulateRequest(
                trace_id=trace.trace_id,
                config=DetectorConfig(),
                modes=[DetectorMode.FIXED, DetectorMode.CALIBRATED, DetectorMode.CALIBRATED_RECOVERY],
            ),
        )
        replay_benchmarks.append(
            {
                "trace_id": trace.trace_id,
                "label": trace.label,
                "modes": {
                    r.detector_mode.value: {
                        "selections_accepted": r.selections_accepted,
                        "selections_in_fault_window": r.selections_in_fault_window,
                        "wrong_tile_selections": r.wrong_tile_selections,
                        "boundary_saves": r.boundary_saves,
                        "recovery_resumes": r.recovery_resumes,
                        "pauses_triggered": r.pauses_triggered,
                        "holds_aborted": r.holds_aborted,
                    }
                    for r in sim.results
                },
            }
        )

    # Separate real vs synthetic counts for full transparency
    real_sessions = int(conn.execute("SELECT COUNT(*) FROM sessions WHERE is_synthetic = 0").fetchone()[0])
    synth_sessions = int(conn.execute("SELECT COUNT(*) FROM sessions WHERE is_synthetic = 1").fetchone()[0])

    canonical_payload = {
        "project": "Oculatch",
        "include_synthetic": include_synthetic,
        "dataset_counts": {
            "real_sessions": real_sessions,
            "synthetic_sessions": synth_sessions,
        },
        "aggregate_results": aggregate.model_dump(exclude={"generated_at"}),
        "canonical_replay_verification": replay_benchmarks,
        "trials_csv_sha256": hashlib.sha256(trials_csv.encode("utf-8")).hexdigest(),
    }
    digest = hashlib.sha256(
        json.dumps(canonical_payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    ).hexdigest()

    return {
        "generated_at": utc_now_iso(),
        "integrity_sha256": digest,
        "privacy_guarantee": "Zero webcam frames, zero face landmarks, zero personal message drafts stored or exported.",
        **canonical_payload,
    }
