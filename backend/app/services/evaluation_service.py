"""Transactional persistence service for anonymous sessions, trials, and idempotent event batches."""

from __future__ import annotations

import json
import sqlite3
import uuid

from app.db import transaction, utc_now_iso
from app.errors import ConflictError, InvalidStateError, NotFoundError
from app.models.common import DetectorMode, GestureType, InputModality, TaskCode, TrialStatus
from app.models.evaluation import (
    EventBatchRequest,
    EventBatchResponse,
    SessionCreate,
    SessionResponse,
    SessionUpdate,
    TrialCreate,
    TrialResponse,
    TrialUpdate,
)


def _row_to_session(row: sqlite3.Row) -> SessionResponse:
    return SessionResponse(
        session_id=row["session_id"],
        participant_id=row["participant_id"],
        profile_id=row["profile_id"],
        detector_mode=DetectorMode(row["detector_mode"]),
        gesture_type=GestureType(row["gesture_type"]),
        input_modality=InputModality(row["input_modality"]),
        scan_interval_ms=int(row["scan_interval_ms"]),
        profile_version=int(row["profile_version"]),
        is_synthetic=bool(row["is_synthetic"]),
        lighting_condition=row["lighting_condition"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
    )


def _row_to_trial(row: sqlite3.Row) -> TrialResponse:
    return TrialResponse(
        trial_id=row["trial_id"],
        session_id=row["session_id"],
        task_code=TaskCode(row["task_code"]),
        condition_code=row["condition_code"],
        client_start_elapsed_ms=int(row["client_start_elapsed_ms"]),
        client_end_elapsed_ms=int(row["client_end_elapsed_ms"]) if row["client_end_elapsed_ms"] is not None else None,
        expected_action_count=int(row["expected_action_count"]),
        intentional_attempts=int(row["intentional_attempts"]),
        intentional_misses=int(row["intentional_misses"]),
        unintended_selections=int(row["unintended_selections"]),
        recovery_errors=int(row["recovery_errors"]),
        boundary_errors=int(row["boundary_errors"]),
        boundary_saves=int(row["boundary_saves"]),
        speech_repair_count=int(row["speech_repair_count"]),
        task_duration_ms=int(row["task_duration_ms"]) if row["task_duration_ms"] is not None else None,
        task_success=bool(row["task_success"]) if row["task_success"] is not None else None,
        status=TrialStatus(row["status"]),
        interruption_flag=bool(row["interruption_flag"]),
        outcome_reason=row["outcome_reason"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def ensure_participant_in_tx(conn: sqlite3.Connection, participant_id: str, now: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO participants (participant_id, created_at) VALUES (?, ?)",
        (participant_id, now),
    )


def create_session(conn: sqlite3.Connection, payload: SessionCreate) -> SessionResponse:
    session_id = payload.session_id or f"ses_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    if payload.profile_id:
        profile = conn.execute(
            "SELECT profile_id, participant_id FROM calibration_profiles WHERE profile_id = ?",
            (payload.profile_id,),
        ).fetchone()
        if not profile:
            raise NotFoundError(f"Calibration profile '{payload.profile_id}' not found.")
        if profile["participant_id"] != payload.participant_id:
            raise InvalidStateError(
                f"Calibration profile '{payload.profile_id}' belongs to a different participant."
            )

    try:
        with transaction(conn):
            ensure_participant_in_tx(conn, payload.participant_id, now)
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, participant_id, profile_id, detector_mode, gesture_type,
                    input_modality, scan_interval_ms, profile_version, is_synthetic,
                    lighting_condition, started_at, ended_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    session_id,
                    payload.participant_id,
                    payload.profile_id,
                    payload.detector_mode.value,
                    payload.gesture_type.value,
                    payload.input_modality.value,
                    payload.scan_interval_ms,
                    payload.profile_version,
                    1 if payload.is_synthetic else 0,
                    payload.lighting_condition,
                    now,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Session '{session_id}' already exists.") from exc

    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return _row_to_session(row)


def get_session_or_404(conn: sqlite3.Connection, session_id: str) -> SessionResponse:
    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise NotFoundError(f"Session '{session_id}' not found.")
    return _row_to_session(row)


def update_session(conn: sqlite3.Connection, session_id: str, payload: SessionUpdate) -> SessionResponse:
    existing = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not existing:
        raise NotFoundError(f"Session '{session_id}' not found.")

    ended_at = payload.ended_at or existing["ended_at"] or utc_now_iso()
    lighting = payload.lighting_condition or existing["lighting_condition"]

    with transaction(conn):
        conn.execute(
            "UPDATE sessions SET ended_at = ?, lighting_condition = ? WHERE session_id = ?",
            (ended_at, lighting, session_id),
        )

    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return _row_to_session(row)


def create_trial(conn: sqlite3.Connection, session_id: str, payload: TrialCreate) -> TrialResponse:
    session_row = conn.execute("SELECT session_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not session_row:
        raise NotFoundError(f"Session '{session_id}' not found.")

    trial_id = payload.trial_id or f"trl_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    try:
        with transaction(conn):
            conn.execute(
                """
                INSERT INTO trials (
                    trial_id, session_id, task_code, condition_code,
                    client_start_elapsed_ms, client_end_elapsed_ms,
                    expected_action_count, interruption_flag,
                    status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, NULL, ?, ?, 'RUNNING', ?, ?)
                """,
                (
                    trial_id,
                    session_id,
                    payload.task_code.value,
                    payload.condition_code,
                    payload.client_start_elapsed_ms,
                    payload.expected_action_count,
                    1 if payload.interruption_flag else 0,
                    now,
                    now,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Trial '{trial_id}' already exists.") from exc

    row = conn.execute("SELECT * FROM trials WHERE trial_id = ?", (trial_id,)).fetchone()
    return _row_to_trial(row)


def update_trial(conn: sqlite3.Connection, trial_id: str, payload: TrialUpdate) -> TrialResponse:
    existing = conn.execute("SELECT * FROM trials WHERE trial_id = ?", (trial_id,)).fetchone()
    if not existing:
        raise NotFoundError(f"Trial '{trial_id}' not found.")

    start_ms = int(existing["client_start_elapsed_ms"])
    end_ms = payload.client_end_elapsed_ms if payload.client_end_elapsed_ms is not None else existing["client_end_elapsed_ms"]
    if end_ms is not None and end_ms < start_ms:
        raise InvalidStateError(
            f"client_end_elapsed_ms ({end_ms}) cannot be earlier than client_start_elapsed_ms ({start_ms})."
        )

    duration_ms = payload.task_duration_ms
    if duration_ms is None and end_ms is not None:
        duration_ms = int(end_ms) - start_ms
    elif duration_ms is None:
        duration_ms = existing["task_duration_ms"]

    attempts = (
        payload.intentional_attempts
        if payload.intentional_attempts is not None
        else int(existing["intentional_attempts"])
    )
    misses = (
        payload.intentional_misses
        if payload.intentional_misses is not None
        else int(existing["intentional_misses"])
    )
    if misses > attempts:
        raise InvalidStateError("intentional_misses cannot exceed intentional_attempts.")

    next_status = payload.status.value if payload.status is not None else existing["status"]
    task_success = (
        (1 if payload.task_success else 0)
        if payload.task_success is not None
        else existing["task_success"]
    )
    # Automatically infer final status if caller set task_success without explicit status
    if payload.status is None and payload.task_success is not None and next_status == TrialStatus.RUNNING.value:
        next_status = TrialStatus.COMPLETED.value if payload.task_success else TrialStatus.FAILED.value

    with transaction(conn):
        conn.execute(
            """
            UPDATE trials
            SET client_end_elapsed_ms = ?,
                task_duration_ms = ?,
                intentional_attempts = ?,
                intentional_misses = ?,
                unintended_selections = ?,
                recovery_errors = ?,
                boundary_errors = ?,
                boundary_saves = ?,
                speech_repair_count = ?,
                task_success = ?,
                status = ?,
                interruption_flag = ?,
                outcome_reason = ?,
                updated_at = ?
            WHERE trial_id = ?
            """,
            (
                end_ms,
                duration_ms,
                attempts,
                misses,
                payload.unintended_selections
                if payload.unintended_selections is not None
                else int(existing["unintended_selections"]),
                payload.recovery_errors
                if payload.recovery_errors is not None
                else int(existing["recovery_errors"]),
                payload.boundary_errors
                if payload.boundary_errors is not None
                else int(existing["boundary_errors"]),
                payload.boundary_saves
                if payload.boundary_saves is not None
                else int(existing["boundary_saves"]),
                payload.speech_repair_count
                if payload.speech_repair_count is not None
                else int(existing["speech_repair_count"]),
                task_success,
                next_status,
                (1 if payload.interruption_flag else 0)
                if payload.interruption_flag is not None
                else int(existing["interruption_flag"]),
                payload.outcome_reason if payload.outcome_reason is not None else existing["outcome_reason"],
                utc_now_iso(),
                trial_id,
            ),
        )

    row = conn.execute("SELECT * FROM trials WHERE trial_id = ?", (trial_id,)).fetchone()
    return _row_to_trial(row)


def ingest_event_batch(
    conn: sqlite3.Connection,
    session_id: str,
    payload: EventBatchRequest,
) -> EventBatchResponse:
    session_row = conn.execute("SELECT session_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not session_row:
        raise NotFoundError(f"Session '{session_id}' not found.")

    # Verify all referenced trial_ids exist and belong to this session before writing
    referenced_trial_ids = {ev.trial_id for ev in payload.events if ev.trial_id is not None}
    if referenced_trial_ids:
        placeholders = ",".join("?" for _ in referenced_trial_ids)
        rows = conn.execute(
            f"SELECT trial_id, session_id FROM trials WHERE trial_id IN ({placeholders})",
            tuple(referenced_trial_ids),
        ).fetchall()
        found_map = {r["trial_id"]: r["session_id"] for r in rows}
        for tid in referenced_trial_ids:
            if tid not in found_map:
                raise NotFoundError(f"Referenced trial '{tid}' does not exist.")
            if found_map[tid] != session_id:
                raise InvalidStateError(
                    f"Referenced trial '{tid}' does not belong to session '{session_id}'."
                )

    accepted = 0
    duplicate = 0
    now = utc_now_iso()

    with transaction(conn):
        for ev in payload.events:
            cursor = conn.execute(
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
                    session_id,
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
            if cursor.rowcount == 1:
                accepted += 1
            else:
                duplicate += 1

    return EventBatchResponse(
        session_id=session_id,
        received_count=len(payload.events),
        accepted_count=accepted,
        duplicate_count=duplicate,
    )
