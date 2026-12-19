"""Tests for Session Reliability Watchdog (SRI), Pacing Optimizer, and 4-Tier Adaptation Policy."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_reliability_watchdog_sri_and_drift_detection(client: TestClient) -> None:
    # Create calibrated profile with baseline neutral EAR ~0.30
    cal = client.post(
        "/api/calibration/analyze",
        json={
            "participant_id": "P-REL1",
            "gesture_type": "LONG_BLINK",
            "ordinary_samples": [0.30] * 16,
            "deliberate_samples": [0.12, 0.13, 0.12, 0.11],
            "persist": True,
        },
    ).json()

    ses = client.post(
        "/api/sessions",
        json={
            "participant_id": "P-REL1",
            "profile_id": cal["profile_id"],
            "detector_mode": "CALIBRATED_RECOVERY",
        },
    ).json()["session_id"]

    # Window 1: optimal -> STABLE
    w1 = client.post(
        f"/api/sessions/{ses}/telemetry",
        json={
            "client_start_ms": 0,
            "client_end_ms": 15000,
            "median_neutral_ear": 0.30,
            "mean_visual_quality": 0.94,
            "glare_ratio": 0.02,
            "dropped_frame_ratio": 0.01,
            "aborted_holds": 0,
        },
    )
    assert w1.status_code == 201
    assert w1.json()["status"] == "STABLE"
    assert w1.json()["sri_score"] >= 90.0

    # Window 2: 25% EAR baseline drift (0.30 -> 0.225) -> RECALIBRATION_RECOMMENDED
    w2 = client.post(
        f"/api/sessions/{ses}/telemetry",
        json={
            "client_start_ms": 15000,
            "client_end_ms": 30000,
            "median_neutral_ear": 0.225,
            "mean_visual_quality": 0.80,
            "dropped_frame_ratio": 0.02,
            "aborted_holds": 1,
        },
    )
    assert w2.status_code == 201
    assert w2.json()["baseline_drift_pct"] == 25.0
    assert w2.json()["status"] == "RECALIBRATION_RECOMMENDED"

    # Window 3: severe low quality -> SWITCH_MODALITY
    w3 = client.post(
        f"/api/sessions/{ses}/telemetry",
        json={
            "client_start_ms": 30000,
            "client_end_ms": 45000,
            "median_neutral_ear": 0.28,
            "mean_visual_quality": 0.25,
            "glare_ratio": 0.60,
            "dropped_frame_ratio": 0.45,
            "aborted_holds": 4,
        },
    )
    assert w3.json()["status"] == "SWITCH_MODALITY"

    summary = client.get(f"/api/sessions/{ses}/reliability").json()
    assert summary["window_count"] == 3
    assert summary["current_status"] == "SWITCH_MODALITY"
    assert summary["max_baseline_drift_pct"] == 25.0


def test_pacing_optimizer_speedup_and_slowdown(client: TestClient) -> None:
    ses = client.post(
        "/api/sessions",
        json={"participant_id": "P-PACE", "detector_mode": "CALIBRATED_RECOVERY", "scan_interval_ms": 1400},
    ).json()["session_id"]

    # 8 clean fast selections -> OPTIONAL_SPEED_UP
    clean_events = [
        {
            "event_id": f"p_clean_{i}",
            "client_elapsed_ms": 2000 * (i + 1),
            "event_type": "SELECTION_ACCEPTED",
            "detector_state": "ARMED",
            "onset_to_accept_ms": 700,
        }
        for i in range(8)
    ]
    client.post(f"/api/sessions/{ses}/events", json={"events": clean_events})
    rec1 = client.get(f"/api/sessions/{ses}/pacing-recommendation").json()
    assert rec1["action"] == "OPTIONAL_SPEED_UP"
    assert rec1["recommended_scan_interval_ms"] < 1400
    assert rec1["requires_user_approval"] is True

    # Add 4 aborted holds in recent window -> PAUSE_FOR_REST
    abort_events = [
        {
            "event_id": f"p_abort_{i}",
            "client_elapsed_ms": 20000 + 2000 * i,
            "event_type": "HOLD_ABORTED",
            "detector_state": "PAUSED",
            "reason_code": "LOW_VISUAL_QUALITY",
        }
        for i in range(4)
    ]
    client.post(f"/api/sessions/{ses}/events", json={"events": abort_events})
    rec2 = client.get(f"/api/sessions/{ses}/pacing-recommendation").json()
    assert rec2["action"] == "PAUSE_FOR_REST"
    assert rec2["recommended_scan_interval_ms"] > 1400


def test_environment_adaptation_four_tiers(client: TestClient) -> None:
    # Tier 0: Optimal
    r0 = client.post("/api/adaptation/evaluate", json={"luma_mean": 140.0}).json()
    assert r0["tier"] == "TIER_0_OPTIMAL"
    assert r0["allow_vision_commands"] is True
    assert r0["enable_low_light_enhancement"] is False

    # Tier 1: Dim lighting -> soft enhancement, vision allowed
    r1 = client.post(
        "/api/adaptation/evaluate",
        json={"luma_mean": 40.0, "contrast_std": 20.0, "landmark_stability": 0.82},
    ).json()
    assert r1["tier"] == "TIER_1_SOFT_ENHANCE"
    assert r1["allow_vision_commands"] is True
    assert r1["enable_low_light_enhancement"] is True

    # Tier 2: Eye glare while brows remain clear -> pause & prompt EYEBROW_RAISE
    r2 = client.post(
        "/api/adaptation/evaluate",
        json={
            "current_gesture": "LONG_BLINK",
            "luma_mean": 140.0,
            "glare_ratio": 0.45,
            "brow_landmarks_clear": True,
        },
    ).json()
    assert r2["tier"] == "TIER_2_MODALITY_SHIFT_PROMPT"
    assert r2["allow_vision_commands"] is False
    assert r2["recommended_gesture"] == "EYEBROW_RAISE"

    # Tier 3: Pitch darkness / no face -> hardware fallback
    r3 = client.post(
        "/api/adaptation/evaluate",
        json={
            "luma_mean": 5.0,
            "face_detected": False,
            "available_modalities": ["WEBCAM", "KEYBOARD", "EXTERNAL_SWITCH"],
        },
    ).json()
    assert r3["tier"] == "TIER_3_HARDWARE_FALLBACK"
    assert r3["allow_vision_commands"] is False
    assert r3["recommended_modality"] == "EXTERNAL_SWITCH"
