"""Trace persistence and 3-detector comparative simulation service."""

from __future__ import annotations

import json
import sqlite3
import uuid

from app.db import transaction, utc_now_iso
from app.errors import ConflictError, NotFoundError
from app.models.common import GestureType
from app.models.replay import (
    SignalFrame,
    SimulateRequest,
    SimulateResponse,
    TraceCreateRequest,
    TraceDetail,
    TraceSummary,
)
from app.services.detectors import run_detector
from app.services.fault_injectors import apply_fault_injections


def _duration_from_frames(frames: list[SignalFrame]) -> float:
    if len(frames) < 2:
        return 0.0
    return round(max(0.0, frames[-1].t_ms - frames[0].t_ms), 2)


def list_traces(conn: sqlite3.Connection) -> list[TraceSummary]:
    rows = conn.execute(
        "SELECT * FROM signal_traces ORDER BY is_canonical DESC, created_at DESC"
    ).fetchall()
    summaries: list[TraceSummary] = []
    for row in rows:
        raw_frames = json.loads(row["samples_json"])
        duration = round(max(0.0, raw_frames[-1]["t_ms"] - raw_frames[0]["t_ms"]), 2) if len(raw_frames) >= 2 else 0.0
        summaries.append(
            TraceSummary(
                trace_id=row["trace_id"],
                label=row["label"],
                description=row["description"],
                gesture_type=GestureType(row["gesture_type"]),
                is_canonical=bool(row["is_canonical"]),
                sample_rate_hz=float(row["sample_rate_hz"]),
                frame_count=int(row["frame_count"]),
                duration_ms=duration,
                created_at=row["created_at"],
            )
        )
    return summaries


def get_trace_detail(conn: sqlite3.Connection, trace_id: str) -> TraceDetail:
    row = conn.execute("SELECT * FROM signal_traces WHERE trace_id = ?", (trace_id,)).fetchone()
    if not row:
        raise NotFoundError(f"Signal trace '{trace_id}' not found.")
    frames = [SignalFrame.model_validate(item) for item in json.loads(row["samples_json"])]
    return TraceDetail(
        trace_id=row["trace_id"],
        label=row["label"],
        description=row["description"],
        gesture_type=GestureType(row["gesture_type"]),
        is_canonical=bool(row["is_canonical"]),
        sample_rate_hz=float(row["sample_rate_hz"]),
        frame_count=len(frames),
        duration_ms=_duration_from_frames(frames),
        created_at=row["created_at"],
        frames=frames,
    )


def create_trace(conn: sqlite3.Connection, payload: TraceCreateRequest) -> TraceSummary:
    trace_id = payload.trace_id or f"trc_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    serialized = json.dumps([f.model_dump() for f in payload.frames])
    try:
        with transaction(conn):
            conn.execute(
                """
                INSERT INTO signal_traces (
                    trace_id, label, description, gesture_type, is_canonical,
                    sample_rate_hz, frame_count, samples_json, created_at
                )
                VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    payload.label,
                    payload.description,
                    payload.gesture_type.value,
                    payload.sample_rate_hz,
                    len(payload.frames),
                    serialized,
                    now,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Signal trace '{trace_id}' already exists.") from exc

    return TraceSummary(
        trace_id=trace_id,
        label=payload.label,
        description=payload.description,
        gesture_type=payload.gesture_type,
        is_canonical=False,
        sample_rate_hz=payload.sample_rate_hz,
        frame_count=len(payload.frames),
        duration_ms=_duration_from_frames(payload.frames),
        created_at=now,
    )


def simulate_replay(conn: sqlite3.Connection, payload: SimulateRequest) -> SimulateResponse:
    if payload.trace_id:
        detail = get_trace_detail(conn, payload.trace_id)
        base_frames = detail.frames
    else:
        base_frames = payload.frames or []

    effective_frames = apply_fault_injections(base_frames, payload.faults)
    results = [run_detector(mode, effective_frames, payload.config) for mode in payload.modes]
    return SimulateResponse(
        source_trace_id=payload.trace_id,
        frame_count=len(effective_frames),
        duration_ms=_duration_from_frames(effective_frames),
        injected_faults=payload.faults,
        results=results,
    )
