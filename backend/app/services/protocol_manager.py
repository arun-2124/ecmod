"""Counterbalanced Latin-Square Evaluation Protocol Manager."""

from __future__ import annotations

import json
import sqlite3

from app.db import transaction, utc_now_iso
from app.errors import NotFoundError
from app.models.common import DetectorMode, TaskCode
from app.models.evaluation import ProtocolBalanceSummary
from app.models.protocol import ConditionTaskProgress, ProtocolStatusResponse
from app.services.evaluation_service import ensure_participant_in_tx

# All 6 balanced permutations of the 3 detector conditions (A=FIXED, B=CALIBRATED, C=CALIBRATED_RECOVERY)
CONDITION_PERMUTATIONS: list[list[DetectorMode]] = [
    [DetectorMode.FIXED, DetectorMode.CALIBRATED, DetectorMode.CALIBRATED_RECOVERY],
    [DetectorMode.CALIBRATED, DetectorMode.CALIBRATED_RECOVERY, DetectorMode.FIXED],
    [DetectorMode.CALIBRATED_RECOVERY, DetectorMode.FIXED, DetectorMode.CALIBRATED],
    [DetectorMode.FIXED, DetectorMode.CALIBRATED_RECOVERY, DetectorMode.CALIBRATED],
    [DetectorMode.CALIBRATED_RECOVERY, DetectorMode.CALIBRATED, DetectorMode.FIXED],
    [DetectorMode.CALIBRATED, DetectorMode.FIXED, DetectorMode.CALIBRATED_RECOVERY],
]

MODE_SHORT_CODE: dict[DetectorMode, str] = {
    DetectorMode.FIXED: "A",
    DetectorMode.CALIBRATED: "B",
    DetectorMode.CALIBRATED_RECOVERY: "C",
}

REQUIRED_TASKS: list[TaskCode] = [TaskCode.T1, TaskCode.T2, TaskCode.T3, TaskCode.T4]
SUPPLEMENTARY_TASKS: list[TaskCode] = [TaskCode.T5, TaskCode.T6, TaskCode.T7]


def _order_label(order: list[DetectorMode]) -> str:
    return "".join(MODE_SHORT_CODE[m] for m in order)


def assign_protocol(conn: sqlite3.Connection, participant_id: str) -> ProtocolStatusResponse:
    """Assign (or fetch existing) counterbalanced condition order for an anonymous participant."""
    existing = conn.execute(
        "SELECT * FROM participant_protocols WHERE participant_id = ?",
        (participant_id,),
    ).fetchone()
    if existing:
        return get_protocol_status(conn, participant_id)

    now = utc_now_iso()
    with transaction(conn):
        ensure_participant_in_tx(conn, participant_id, now)
        counts_rows = conn.execute(
            "SELECT assigned_index, COUNT(*) AS cnt FROM participant_protocols GROUP BY assigned_index"
        ).fetchall()
        counts = {idx: 0 for idx in range(len(CONDITION_PERMUTATIONS))}
        for row in counts_rows:
            idx = int(row["assigned_index"])
            if idx in counts:
                counts[idx] = int(row["cnt"])

        # Choose the least-used permutation index (ties broken in ascending index order)
        chosen_idx = min(counts.keys(), key=lambda idx: (counts[idx], idx))
        chosen_order = CONDITION_PERMUTATIONS[chosen_idx]
        conn.execute(
            """
            INSERT INTO participant_protocols (participant_id, condition_order_json, assigned_index, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (participant_id, json.dumps([m.value for m in chosen_order]), chosen_idx, now),
        )

    return get_protocol_status(conn, participant_id)


def get_protocol_status(conn: sqlite3.Connection, participant_id: str) -> ProtocolStatusResponse:
    row = conn.execute(
        "SELECT * FROM participant_protocols WHERE participant_id = ?",
        (participant_id,),
    ).fetchone()
    if not row:
        raise NotFoundError(f"Protocol assignment for participant '{participant_id}' not found.")

    order = [DetectorMode(m) for m in json.loads(row["condition_order_json"])]

    # Collect completed/failed/aborted (i.e. executed) tasks per detector_mode for real sessions
    task_rows = conn.execute(
        """
        SELECT s.detector_mode, t.task_code
        FROM trials t
        JOIN sessions s ON t.session_id = s.session_id
        WHERE s.participant_id = ? AND s.is_synthetic = 0 AND t.status != 'RUNNING'
        """,
        (participant_id,),
    ).fetchall()
    completed_by_mode: dict[DetectorMode, set[TaskCode]] = {m: set() for m in order}
    for t_row in task_rows:
        mode = DetectorMode(t_row["detector_mode"])
        if mode in completed_by_mode:
            completed_by_mode[mode].add(TaskCode(t_row["task_code"]))

    progress: list[ConditionTaskProgress] = []
    for mode in order:
        done = sorted(completed_by_mode[mode], key=lambda tc: tc.value)
        missing = [tc for tc in REQUIRED_TASKS if tc not in completed_by_mode[mode]]
        progress.append(
            ConditionTaskProgress(
                detector_mode=mode,
                required_tasks=REQUIRED_TASKS,
                supplementary_tasks=SUPPLEMENTARY_TASKS,
                completed_tasks=done,
                missing_required_tasks=missing,
                is_required_complete=len(missing) == 0,
            )
        )

    return ProtocolStatusResponse(
        participant_id=participant_id,
        assigned_index=int(row["assigned_index"]),
        condition_order=order,
        order_label=_order_label(order),
        progress=progress,
        all_required_complete=all(p.is_required_complete for p in progress),
        created_at=row["created_at"],
    )


def get_protocol_balance_summary(conn: sqlite3.Connection) -> ProtocolBalanceSummary:
    rows = conn.execute("SELECT assigned_index FROM participant_protocols").fetchall()
    perm_counts = {_order_label(p): 0 for p in CONDITION_PERMUTATIONS}
    for row in rows:
        idx = int(row["assigned_index"])
        if 0 <= idx < len(CONDITION_PERMUTATIONS):
            label = _order_label(CONDITION_PERMUTATIONS[idx])
            perm_counts[label] += 1

    counts = list(perm_counts.values())
    total = sum(counts)
    is_balanced = (max(counts) - min(counts) <= 1) if total > 0 else True
    return ProtocolBalanceSummary(
        total_assigned_participants=total,
        permutation_counts=perm_counts,
        is_balanced=is_balanced,
    )
