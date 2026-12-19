"""Tests verifying all 6 detector correctness criteria (C1-C6) and fault injectors."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.models.common import BoundaryPolicy, DetectorMode
from app.models.replay import DetectorConfig, SignalFrame
from app.services.detectors import run_detector


def _make_clean_blink_trace(step_ms: float, blink_start: float = 1000.0, blink_dur: float = 750.0, total: float = 3000.0) -> list[SignalFrame]:
    frames: list[SignalFrame] = []
    t = 0.0
    while t <= total:
        active = blink_start <= t <= (blink_start + blink_dur)
        frames.append(
            SignalFrame(
                t_ms=round(t, 2),
                ear=0.13 if active else 0.31,
                blink_score=0.88 if active else 0.07,
                scan_tile_id="TILE_YES",
                expected_tile_id="TILE_YES" if active else None,
                tile_time_remaining_ms=600.0,
            )
        )
        t += step_ms
    return frames


def test_c1_camera_cover_and_eyes_closed_return_zero_recovery_leakage(client: TestClient) -> None:
    # Canonical T4: mid-blink camera cover -> resume-only gesture -> clean select
    sim_t4 = client.post("/api/replay/simulate", json={"trace_id": "canon_t4_camera_cover_recovery"}).json()
    by_mode = {r["detector_mode"]: r for r in sim_t4["results"]}

    mode_c = by_mode["CALIBRATED_RECOVERY"]
    assert mode_c["selections_in_fault_window"] == 0
    assert mode_c["holds_aborted"] >= 1
    assert mode_c["pauses_triggered"] >= 1
    assert mode_c["recovery_resumes"] == 1
    # First post-recovery gesture ONLY resumed; only the second gesture selected!
    assert mode_c["selections_accepted"] == 1

    # Mode B auto-resumes without resume-only gate -> selects on BOTH post-cover gestures
    mode_b = by_mode["CALIBRATED"]
    assert mode_b["recovery_resumes"] == 0
    assert mode_b["selections_accepted"] == 2

    # Canonical T5: return with eyes closed for 900ms -> Mode C blocks completely; Mode A misfires!
    sim_t5 = client.post("/api/replay/simulate", json={"trace_id": "canon_t5_eyes_closed_return"}).json()
    by_mode_t5 = {r["detector_mode"]: r for r in sim_t5["results"]}
    assert by_mode_t5["CALIBRATED_RECOVERY"]["selections_accepted"] == 0
    assert by_mode_t5["CALIBRATED_RECOVERY"]["selections_in_fault_window"] == 0
    assert by_mode_t5["FIXED"]["selections_accepted"] == 1


def test_c2_max_hold_sleep_guard_and_single_shot() -> None:
    # Holding eyes closed for 3200 ms (> hold_max_ms=2500) must NOT fire upon opening
    sleep_frames = _make_clean_blink_trace(step_ms=33.0, blink_start=500.0, blink_dur=3200.0, total=4500.0)
    res_sleep = run_detector(DetectorMode.CALIBRATED_RECOVERY, sleep_frames, DetectorConfig())
    assert res_sleep.selections_accepted == 0
    assert any(e.reason_code.value == "HOLD_TOO_LONG" for e in res_sleep.events)

    # Single valid 800ms blink fires exactly once
    valid_frames = _make_clean_blink_trace(step_ms=33.0, blink_start=500.0, blink_dur=800.0, total=2200.0)
    res_valid = run_detector(DetectorMode.CALIBRATED_RECOVERY, valid_frames, DetectorConfig())
    assert res_valid.selections_accepted == 1


def test_c3_natural_blinks_and_head_nod_rejected(client: TestClient) -> None:
    sim = client.post("/api/replay/simulate", json={"trace_id": "canon_t1_natural_and_nod"}).json()
    by_mode = {r["detector_mode"]: r for r in sim["results"]}
    assert by_mode["CALIBRATED_RECOVERY"]["selections_accepted"] == 0
    # Mode A (FIXED) has no head-pitch gate and misfires on the downward nod
    assert by_mode["FIXED"]["selections_accepted"] >= 1


def test_c4_boundary_onset_lock_and_glare_protection(client: TestClient) -> None:
    # Default policy: LOCK_ONSET_TILE saves TILE_YES while Mode A/B drift onto TILE_NO + glare triggers misfire
    sim = client.post("/api/replay/simulate", json={"trace_id": "canon_t7_boundary_and_glare"}).json()
    by_mode = {r["detector_mode"]: r for r in sim["results"]}

    mode_c = by_mode["CALIBRATED_RECOVERY"]
    assert mode_c["selections_accepted"] == 1
    assert mode_c["wrong_tile_selections"] == 0
    assert mode_c["boundary_saves"] == 1
    assert mode_c["selections_in_fault_window"] == 0

    mode_a = by_mode["FIXED"]
    assert mode_a["wrong_tile_selections"] >= 1
    assert mode_a["selections_in_fault_window"] >= 1

    # Alternate testable policy: REJECT_AMBIGUOUS rejects the boundary blink cleanly
    sim_rej = client.post(
        "/api/replay/simulate",
        json={
            "trace_id": "canon_t7_boundary_and_glare",
            "config": {"boundary_policy": BoundaryPolicy.REJECT_AMBIGUOUS.value},
            "modes": ["CALIBRATED_RECOVERY"],
        },
    ).json()
    assert sim_rej["results"][0]["selections_accepted"] == 0


def test_c5_timestamp_invariance_across_15_30_60_fps() -> None:
    cfg = DetectorConfig()
    for step_ms in (66.67, 33.33, 16.67):  # ~15 FPS, ~30 FPS, ~60 FPS
        frames = _make_clean_blink_trace(step_ms=step_ms, blink_start=600.0, blink_dur=760.0, total=2200.0)
        res = run_detector(DetectorMode.CALIBRATED_RECOVERY, frames, cfg)
        assert res.selections_accepted == 1


def test_c6_fault_injection_api_and_custom_trace_creation(client: TestClient) -> None:
    # Overlay stale_frame_jitter onto clean T2 trace mid-blink
    sim = client.post(
        "/api/replay/simulate",
        json={
            "trace_id": "canon_t2_clean_selection",
            "faults": [{"fault_type": "stale_frame_jitter", "start_ms": 1500.0, "duration_ms": 350.0}],
        },
    )
    assert sim.status_code == 200
    by_mode = {r["detector_mode"]: r for r in sim.json()["results"]}
    assert by_mode["CALIBRATED_RECOVERY"]["selections_accepted"] == 0
    assert by_mode["CALIBRATED_RECOVERY"]["holds_aborted"] >= 1

    # Save a custom anonymous trace and retrieve it
    custom_frames = [f.model_dump() for f in _make_clean_blink_trace(step_ms=50.0, total=2000.0)]
    create_resp = client.post(
        "/api/replay/traces",
        json={
            "label": "Pilot Volunteer Trace 1",
            "description": "Clean 20Hz anonymous trace",
            "sample_rate_hz": 20.0,
            "frames": custom_frames,
        },
    )
    assert create_resp.status_code == 201
    trace_id = create_resp.json()["trace_id"]
    detail = client.get(f"/api/replay/traces/{trace_id}")
    assert detail.status_code == 200
    assert detail.json()["frame_count"] == len(custom_frames)
