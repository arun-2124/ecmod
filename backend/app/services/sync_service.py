"""Atomic offline-first outbox synchronization service."""

from __future__ import annotations

import json
import sqlite3

from app.db import transaction, utc_now_iso
from app.errors import InvalidStateError
from app.models.common import TrialStatus
from app.models.sync import SyncBundleRequest, SyncBundleResponse, SyncEntityReceipt
from app.services.evaluation_service import ensure_participant_in_tx


def sync_offline_bundle(conn: sqlite3.Connection, bundle: SyncBundleRequest) -> SyncBundleResponse:
    """Reconcile an offline frontend outbox atomically inside one SQLite transaction."""
    now = utc_now_iso()
    profile_receipt = SyncEntityReceipt()
    session_receipt = SyncEntityReceipt()
    trial_receipt = SyncEntityReceipt()
    event_receipt = SyncEntityReceipt()
    window_receipt = SyncEntityReceipt()

    with transaction(conn):
        # 1. Calibration profiles
        for prof in bundle.calibration_profiles:
            ensure_participant_in_tx(conn, prof.participant_id, now)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO calibration_profiles (
                    profile_id, participant_id, profile_version, gesture_type,
                    onset_threshold, release_threshold, hold_ms, hold_max_ms,
                    stale_gap_ms, stable_neutral_ms, baseline_neutral_median,
                    separability_score, cohens_d, overlap_ratio, verdict,
                    recommended_action, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prof.profile_id,
                    prof.participant_id,
                    prof.profile_version,
                    prof.gesture_type.value,
                    prof.onset_threshold,
                    prof.release_threshold,
                    prof.hold_ms,
                    prof.hold_max_ms,
                    prof.stale_gap_ms,
                    prof.stable_neutral_ms,
                    prof.baseline_neutral_median,
                    prof.separability_score,
                    prof.cohens_d,
                    prof.overlap_ratio,
                    prof.verdict.value,
                    prof.recommended_action.value,
                    prof.created_at or now,
                ),
            )
            if cur.rowcount == 1:
                profile_receipt.accepted += 1
            else:
                profile_receipt.duplicate += 1

        # 2. Sessions
        for ses in bundle.sessions:
            if not ses.session_id:
                raise InvalidStateError("Offline sync sessions must include a client-generated session_id.")
            ensure_participant_in_tx(conn, ses.participant_id, now)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO sessions (
                    session_id, participant_id, profile_id, detector_mode, gesture_type,
                    input_modality, scan_interval_ms, profile_version, is_synthetic,
                    lighting_condition, started_at, ended_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    ses.session_id,
                    ses.participant_id,
                    ses.profile_id,
                    ses.detector_mode.value,
                    ses.gesture_type.value,
                    ses.input_modality.value,
                    ses.scan_interval_ms,
                    ses.profile_version,
                    1 if ses.is_synthetic else 0,
                    ses.lighting_condition,
                    now,
                ),
            )
            if cur.rowcount == 1:
                session_receipt.accepted += 1
            else:
                session_receipt.duplicate += 1

        # 3. Trials (insert + optional completion update)
        for trl in bundle.trials:
            ses_exists = conn.execute(
                "SELECT session_id FROM sessions WHERE session_id = ?",
                (trl.session_id,),
            ).fetchone()
            if not ses_exists:
                raise InvalidStateError(
                    f"Trial '{trl.trial_id}' references unknown session '{trl.session_id}'."
                )

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO trials (
                    trial_id, session_id, task_code, condition_code,
                    client_start_elapsed_ms, client_end_elapsed_ms,
                    expected_action_count, interruption_flag,
                    status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, NULL, ?, ?, 'RUNNING', ?, ?)
                """,
                (
                    trl.trial_id,
                    trl.session_id,
                    trl.task_code.value,
                    trl.condition_code,
                    trl.client_start_elapsed_ms,
                    trl.expected_action_count,
                    1 if trl.interruption_flag else 0,
                    now,
                    now,
                ),
            )
            if cur.rowcount == 1:
                trial_receipt.accepted += 1
            else:
                trial_receipt.duplicate += 1

            if trl.finish_update is not None:
                upd = trl.finish_update
                existing = conn.execute("SELECT * FROM trials WHERE trial_id = ?", (trl.trial_id,)).fetchone()
                start_ms = int(existing["client_start_elapsed_ms"])
                end_ms = upd.client_end_elapsed_ms if upd.client_end_elapsed_ms is not None else existing["client_end_elapsed_ms"]
                if end_ms is not None and end_ms < start_ms:
                    raise InvalidStateError(f"Trial '{trl.trial_id}' has end_ms < start_ms.")
                duration_ms = upd.task_duration_ms
                if duration_ms is None and end_ms is not None:
                    duration_ms = int(end_ms) - start_ms
                elif duration_ms is None:
                    duration_ms = existing["task_duration_ms"]

                next_status = upd.status.value if upd.status is not None else existing["status"]
                task_success = (
                    (1 if upd.task_success else 0)
                    if upd.task_success is not None
                    else existing["task_success"]
                )
                if upd.status is None and upd.task_success is not None and next_status == TrialStatus.RUNNING.value:
                    next_status = TrialStatus.COMPLETED.value if upd.task_success else TrialStatus.FAILED.value

                conn.execute(
                    """
                    UPDATE trials
                    SET client_end_elapsed_ms = ?,
                        task_duration_ms = ?,
                        intentional_attempts = COALESCE(?, intentional_attempts),
                        intentional_misses = COALESCE(?, intentional_misses),
                        unintended_selections = COALESCE(?, unintended_selections),
                        recovery_errors = COALESCE(?, recovery_errors),
                        boundary_errors = COALESCE(?, boundary_errors),
                        boundary_saves = COALESCE(?, boundary_saves),
                        speech_repair_count = COALESCE(?, speech_repair_count),
                        task_success = ?,
                        status = ?,
                        interruption_flag = COALESCE(?, interruption_flag),
                        outcome_reason = COALESCE(?, outcome_reason),
                        updated_at = ?
                    WHERE trial_id = ?
                    """,
                    (
                        end_ms,
                        duration_ms,
                        upd.intentional_attempts,
                        upd.intentional_misses,
                        upd.unintended_selections,
                        upd.recovery_errors,
                        upd.boundary_errors,
                        upd.boundary_saves,
                        upd.speech_repair_count,
                        task_success,
                        next_status,
                        (1 if upd.interruption_flag else 0) if upd.interruption_flag is not None else None,
                        upd.outcome_reason,
                        now,
                        trl.trial_id,
                    ),
                )
                trial_receipt.updated += 1

        # 4. Event batches
        for batch in bundle.event_batches:
            ses_exists = conn.execute(
                "SELECT session_id FROM sessions WHERE session_id = ?",
                (batch.session_id,),
            ).fetchone()
            if not ses_exists:
                raise InvalidStateError(f"Event batch references unknown session '{batch.session_id}'.")

            for ev in batch.events:
                if ev.trial_id is not None:
                    t_row = conn.execute(
                        "SELECT session_id FROM trials WHERE trial_id = ?",
                        (ev.trial_id,),
                    ).fetchone()
                    if not t_row or t_row["session_id"] != batch.session_id:
                        raise InvalidStateError(
                            f"Event '{ev.event_id}' references invalid trial '{ev.trial_id}' for session '{batch.session_id}'."
                        )

                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO events (
                        event_id, session_id, trial_id, client_elapsed_ms,
                        event_type, detector_state, reason_code,
                        onset_to_accept_ms, boundary_offset_ms, visual_quality,
                        metadata_json, ingested_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ev.event_id,
                        batch.session_id,
                        ev.trial_id,
                        ev.client_elapsed_ms,
                        ev.event_type.value,
                        ev.detector_state.value,
                        ev.reason_code.value if ev.reason_code else None,
                        ev.onset_to_accept_ms,
                        ev.boundary_offset_ms,
                        ev.visual_quality,
                        json.dumps(ev.metadata, sort_keys=True) if ev.metadata is not None else None,
                        now,
                    ),
                )
                if cur.rowcount == 1:
                    event_receipt.accepted += 1
                else:
                    event_receipt.duplicate += 1

        # 5. Reliability windows
        for win in bundle.reliability_windows:
            ses_exists = conn.execute(
                "SELECT session_id FROM sessions WHERE session_id = ?",
                (win.session_id,),
            ).fetchone()
            if not ses_exists:
                raise InvalidStateError(f"Reliability window references unknown session '{win.session_id}'.")
            if win.client_end_ms < win.client_start_ms:
                raise InvalidStateError(f"Reliability window '{win.window_id}' has end_ms < start_ms.")

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO reliability_windows (
                    window_id, session_id, client_start_ms, client_end_ms,
                    median_neutral_ear, mean_visual_quality, mean_luma, glare_ratio,
                    dropped_frame_ratio, aborted_holds, baseline_drift_pct,
                    sri_score, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    win.window_id,
                    win.session_id,
                    win.client_start_ms,
                    win.client_end_ms,
                    win.median_neutral_ear,
                    win.mean_visual_quality,
                    win.mean_luma,
                    win.glare_ratio,
                    win.dropped_frame_ratio,
                    win.aborted_holds,
                    win.baseline_drift_pct,
                    win.sri_score,
                    win.status.value,
                    now,
                ),
            )
            if cur.rowcount == 1:
                window_receipt.accepted += 1
            else:
                window_receipt.duplicate += 1

    return SyncBundleResponse(
        synced_at=now,
        calibration_profiles=profile_receipt,
        sessions=session_receipt,
        trials=trial_receipt,
        events=event_receipt,
        reliability_windows=window_receipt,
    )
