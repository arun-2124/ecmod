"""Tests for statistical calibration separability analysis and auto-gesture recommender."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_calibration_strong_long_blink_and_profile_versioning(client: TestClient) -> None:
    ordinary = [0.30, 0.31, 0.29, 0.32, 0.30, 0.31, 0.28, 0.30, 0.32, 0.31, 0.29, 0.30, 0.31, 0.28, 0.30, 0.31]
    deliberate = [0.12, 0.13, 0.11, 0.14, 0.12]
    durations = [780, 820, 850, 800, 810]

    r1 = client.post(
        "/api/calibration/analyze",
        json={
            "participant_id": "P-CAL1",
            "gesture_type": "LONG_BLINK",
            "ordinary_samples": ordinary,
            "deliberate_samples": deliberate,
            "deliberate_durations_ms": durations,
            "persist": True,
        },
    )
    assert r1.status_code == 200
    body = r1.json()
    assert body["verdict"] == "STRONG"
    assert body["recommended_action"] == "keep_gesture"
    assert body["separability_score"] >= 0.75
    assert body["overlap_ratio"] == 0.0
    # Hysteresis invariant for EAR: release > onset
    assert body["release_threshold"] > body["onset_threshold"]
    assert body["profile_version"] == 1
    assert len(body["histogram"]) == 10

    # Second calibration increments version to 2
    r2 = client.post(
        "/api/calibration/analyze",
        json={
            "participant_id": "P-CAL1",
            "gesture_type": "LONG_BLINK",
            "ordinary_samples": ordinary,
            "deliberate_samples": deliberate,
            "persist": True,
        },
    )
    assert r2.json()["profile_version"] == 2

    hist = client.get("/api/calibration/profiles/P-CAL1")
    assert hist.status_code == 200
    assert len(hist.json()) == 2
    assert hist.json()[0]["profile_version"] == 2


def test_calibration_overlap_recommends_eyebrow_raise_and_brow_polarity(client: TestClient) -> None:
    # Overlapping EAR distributions (e.g., heavy glasses glare or ptosis)
    ordinary = [0.22, 0.20, 0.24, 0.19, 0.21, 0.23, 0.18, 0.25, 0.21, 0.20, 0.22, 0.19, 0.23, 0.21, 0.20]
    deliberate = [0.20, 0.21, 0.19, 0.22, 0.18]
    r_overlap = client.post(
        "/api/calibration/analyze",
        json={
            "gesture_type": "LONG_BLINK",
            "ordinary_samples": ordinary,
            "deliberate_samples": deliberate,
            "persist": False,
        },
    )
    assert r_overlap.status_code == 200
    assert r_overlap.json()["verdict"] == "OVERLAP"
    assert r_overlap.json()["recommended_action"] == "try_eyebrow_raise"

    # Clean Eyebrow Raise (opposite polarity: deliberate > ordinary)
    ord_brow = [0.10, 0.12, 0.11, 0.09, 0.13, 0.10, 0.11, 0.12, 0.10, 0.11, 0.12, 0.09, 0.11, 0.10, 0.12]
    del_brow = [0.78, 0.82, 0.80, 0.75]
    r_brow = client.post(
        "/api/calibration/analyze",
        json={
            "gesture_type": "EYEBROW_RAISE",
            "ordinary_samples": ord_brow,
            "deliberate_samples": del_brow,
            "persist": False,
        },
    )
    assert r_brow.status_code == 200
    b_body = r_brow.json()
    assert b_body["verdict"] == "STRONG"
    assert b_body["polarity"] == "higher_is_active"
    # Hysteresis invariant for EYEBROW_RAISE: release < onset
    assert b_body["release_threshold"] < b_body["onset_threshold"]
