"""Statistical calibration separability analyzer and hysteresis threshold solver."""

from __future__ import annotations

import math
import sqlite3
import statistics
import uuid

from app.db import transaction, utc_now_iso
from app.errors import InvalidStateError
from app.models.calibration import (
    CalibrationAnalyzeRequest,
    CalibrationAnalyzeResponse,
    CalibrationProfileResponse,
    HistogramBin,
)
from app.models.common import CalibrationVerdict, GestureType, RecommendedAction
from app.services.evaluation_service import ensure_participant_in_tx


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
    weight = pos - lo
    return sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight


def _build_histogram(
    ordinary: list[float],
    deliberate: list[float],
    num_bins: int = 10,
) -> list[HistogramBin]:
    all_vals = ordinary + deliberate
    lo = min(all_vals)
    hi = max(all_vals)
    if math.isclose(lo, hi, abs_tol=1e-9):
        hi = lo + 0.1
    step = (hi - lo) / num_bins
    bins: list[HistogramBin] = []
    for i in range(num_bins):
        b_start = lo + i * step
        b_end = lo + (i + 1) * step
        if i == num_bins - 1:
            o_cnt = sum(1 for v in ordinary if b_start <= v <= b_end + 1e-9)
            d_cnt = sum(1 for v in deliberate if b_start <= v <= b_end + 1e-9)
        else:
            o_cnt = sum(1 for v in ordinary if b_start <= v < b_end)
            d_cnt = sum(1 for v in deliberate if b_start <= v < b_end)
        bins.append(
            HistogramBin(
                bin_start=round(b_start, 4),
                bin_end=round(b_end, 4),
                ordinary_count=o_cnt,
                deliberate_count=d_cnt,
            )
        )
    return bins


def analyze_calibration(
    conn: sqlite3.Connection | None,
    payload: CalibrationAnalyzeRequest,
) -> CalibrationAnalyzeResponse:
    """Compute distribution separability, hysteresis thresholds, and gesture recommendation."""
    if payload.gesture_type == GestureType.KEYBOARD_SWITCH:
        raise InvalidStateError("Signal calibration is not applicable to KEYBOARD_SWITCH modality.")

    ordinary_sorted = sorted(payload.ordinary_samples)
    deliberate_sorted = sorted(payload.deliberate_samples)

    # LONG_BLINK uses EAR (active gesture drops BELOW neutral); brow/mouth rises ABOVE neutral
    lower_is_active = payload.gesture_type == GestureType.LONG_BLINK
    polarity = "lower_is_active" if lower_is_active else "higher_is_active"

    ord_median = statistics.median(ordinary_sorted)
    del_median = statistics.median(deliberate_sorted)
    ord_mean = statistics.fmean(ordinary_sorted)
    del_mean = statistics.fmean(deliberate_sorted)

    ord_std = statistics.stdev(ordinary_sorted) if len(ordinary_sorted) > 1 else 0.0
    del_std = statistics.stdev(deliberate_sorted) if len(deliberate_sorted) > 1 else 0.0
    pooled_std = math.sqrt(((ord_std ** 2) + (del_std ** 2)) / 2.0)

    if lower_is_active:
        # Deliberate should be strictly below ordinary
        signed_diff = ord_mean - del_mean
        ord_tail = _percentile(ordinary_sorted, 5.0)
        del_tail = _percentile(deliberate_sorted, 90.0)
        gap = ord_tail - del_tail
        ord_in_del = sum(1 for v in ordinary_sorted if v <= del_tail) / len(ordinary_sorted)
        del_in_ord = sum(1 for v in deliberate_sorted if v >= ord_tail) / len(deliberate_sorted)
        # Hysteresis thresholds: onset closer to deliberate, release strictly closer to neutral
        midpoint = (ord_tail + del_median) / 2.0
        span = max(abs(ord_median - del_median), 0.02)
        onset = max(0.05, min(ord_median - 0.03, midpoint))
        release = min(ord_median - 0.01, onset + max(0.025, 0.22 * span))
        if release <= onset:
            release = onset + 0.02
    else:
        # Deliberate should be strictly above ordinary
        signed_diff = del_mean - ord_mean
        ord_tail = _percentile(ordinary_sorted, 95.0)
        del_tail = _percentile(deliberate_sorted, 10.0)
        gap = del_tail - ord_tail
        ord_in_del = sum(1 for v in ordinary_sorted if v >= del_tail) / len(ordinary_sorted)
        del_in_ord = sum(1 for v in deliberate_sorted if v <= ord_tail) / len(deliberate_sorted)
        midpoint = (ord_tail + del_median) / 2.0
        span = max(abs(del_median - ord_median), 0.02)
        onset = max(ord_median + 0.03, min(0.95, midpoint))
        release = max(ord_median + 0.01, onset - max(0.025, 0.22 * span))
        if release >= onset:
            release = max(0.0, onset - 0.02)

    cohens_d: float | None = None
    if pooled_std > 1e-6:
        cohens_d = round(signed_diff / pooled_std, 4)

    overlap_ratio = round(min(1.0, max(0.0, (ord_in_del + del_in_ord) / 2.0)), 4)

    # Composite separability score in [0.0, 1.0]
    if signed_diff <= 0:
        separability = 0.0
    else:
        spread_norm = max(pooled_std * 2.0, 0.04)
        margin_component = max(0.0, min(1.0, (gap + 0.02) / (spread_norm + 0.06)))
        effect_component = max(0.0, min(1.0, (cohens_d / 3.0) if cohens_d is not None else 1.0))
        non_overlap_component = 1.0 - overlap_ratio
        separability = round(
            max(0.0, min(1.0, 0.45 * non_overlap_component + 0.35 * margin_component + 0.20 * effect_component)),
            4,
        )

    # Determine personalized hold duration
    if payload.deliberate_durations_ms:
        med_dur = statistics.median(payload.deliberate_durations_ms)
        hold_ms = int(max(550, min(950, round(med_dur * 0.78))))
    else:
        hold_ms = 650

    hold_max_ms = 2500
    stale_gap_ms = 220
    stable_neutral_ms = 200

    # Verdict and recommendation
    if separability >= 0.70 and overlap_ratio <= 0.10:
        verdict = CalibrationVerdict.STRONG
        rec_action = RecommendedAction.KEEP_GESTURE
        explanation = (
            f"Clear separation between ordinary movement and deliberate {payload.gesture_type.value} "
            f"(separability={separability:.2f}, overlap={overlap_ratio:.0%}). Safe to lock profile."
        )
    elif separability >= 0.45 and overlap_ratio <= 0.25:
        verdict = CalibrationVerdict.BORDERLINE
        rec_action = RecommendedAction.RETRY_CALIBRATION
        explanation = (
            f"Moderate separation with slight tail overlap (separability={separability:.2f}, overlap={overlap_ratio:.0%}). "
            "Recalibrate under steadier lighting or try a longer deliberate hold."
        )
    else:
        verdict = CalibrationVerdict.OVERLAP
        if payload.gesture_type == GestureType.LONG_BLINK:
            rec_action = RecommendedAction.TRY_EYEBROW_RAISE
            explanation = (
                f"Ordinary blinking overlaps deliberate long blink (separability={separability:.2f}, overlap={overlap_ratio:.0%}). "
                "Recommend switching to Eyebrow Raise or using keyboard/external switch."
            )
        else:
            rec_action = RecommendedAction.USE_KEYBOARD_SWITCH
            explanation = (
                f"High signal overlap for {payload.gesture_type.value} (separability={separability:.2f}, overlap={overlap_ratio:.0%}). "
                "Recommend keyboard or assistive external switch fallback."
            )

    profile_id: str | None = None
    profile_version: int | None = None

    if payload.persist and payload.participant_id and conn is not None:
        profile_id = f"prof_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        with transaction(conn):
            ensure_participant_in_tx(conn, payload.participant_id, now)
            ver_row = conn.execute(
                "SELECT COALESCE(MAX(profile_version), 0) AS max_ver FROM calibration_profiles WHERE participant_id = ?",
                (payload.participant_id,),
            ).fetchone()
            profile_version = int(ver_row["max_ver"]) + 1
            conn.execute(
                """
                INSERT INTO calibration_profiles (
                    profile_id, participant_id, profile_version, gesture_type,
                    onset_threshold, release_threshold, hold_ms, hold_max_ms,
                    stale_gap_ms, stable_neutral_ms, baseline_neutral_median,
                    separability_score, cohens_d, overlap_ratio, verdict,
                    recommended_action, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    payload.participant_id,
                    profile_version,
                    payload.gesture_type.value,
                    round(onset, 4),
                    round(release, 4),
                    hold_ms,
                    hold_max_ms,
                    stale_gap_ms,
                    stable_neutral_ms,
                    round(ord_median, 4),
                    separability,
                    cohens_d,
                    overlap_ratio,
                    verdict.value,
                    rec_action.value,
                    now,
                ),
            )

    return CalibrationAnalyzeResponse(
        profile_id=profile_id,
        profile_version=profile_version,
        gesture_type=payload.gesture_type,
        polarity=polarity,
        ordinary_median=round(ord_median, 4),
        ordinary_tail_p05_or_p95=round(ord_tail, 4),
        deliberate_median=round(del_median, 4),
        deliberate_tail_p90_or_p10=round(del_tail, 4),
        onset_threshold=round(onset, 4),
        release_threshold=round(release, 4),
        hold_ms=hold_ms,
        hold_max_ms=hold_max_ms,
        stale_gap_ms=stale_gap_ms,
        stable_neutral_ms=stable_neutral_ms,
        separability_score=separability,
        cohens_d=cohens_d,
        overlap_ratio=overlap_ratio,
        verdict=verdict,
        recommended_action=rec_action,
        explanation=explanation,
        histogram=_build_histogram(ordinary_sorted, deliberate_sorted, num_bins=10),
    )


def list_participant_profiles(
    conn: sqlite3.Connection,
    participant_id: str,
) -> list[CalibrationProfileResponse]:
    rows = conn.execute(
        """
        SELECT * FROM calibration_profiles
        WHERE participant_id = ?
        ORDER BY profile_version DESC, created_at DESC
        """,
        (participant_id,),
    ).fetchall()
    return [
        CalibrationProfileResponse(
            profile_id=r["profile_id"],
            participant_id=r["participant_id"],
            profile_version=int(r["profile_version"]),
            gesture_type=GestureType(r["gesture_type"]),
            onset_threshold=float(r["onset_threshold"]),
            release_threshold=float(r["release_threshold"]),
            hold_ms=int(r["hold_ms"]),
            hold_max_ms=int(r["hold_max_ms"]),
            stale_gap_ms=int(r["stale_gap_ms"]),
            stable_neutral_ms=int(r["stable_neutral_ms"]),
            baseline_neutral_median=float(r["baseline_neutral_median"]),
            separability_score=float(r["separability_score"]),
            cohens_d=float(r["cohens_d"]) if r["cohens_d"] is not None else None,
            overlap_ratio=float(r["overlap_ratio"]),
            verdict=CalibrationVerdict(r["verdict"]),
            recommended_action=RecommendedAction(r["recommended_action"]),
            created_at=r["created_at"],
        )
        for r in rows
    ]
