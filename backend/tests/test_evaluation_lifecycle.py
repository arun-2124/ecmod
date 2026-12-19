"""Tests for session/trial lifecycle, batched event deduplication, and validation rules."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_full_evaluation_lifecycle_and_deduplication(client: TestClient) -> None:
    # Create session
    ses_resp = client.post(
        "/api/sessions",
        json={
            "participant_id": "P-001",
            "detector_mode": "CALIBRATED_RECOVERY",
            "gesture_type": "LONG_BLINK",
            "scan_interval_ms": 1200,
            "profile_version": 1,
        },
    )
    assert ses_resp.status_code == 201
    session_id = ses_resp.json()["session_id"]

    # Create trial
    trl_resp = client.post(
        f"/api/sessions/{session_id}/trials",
        json={
            "task_code": "T4",
            "condition_code": "C_RECOVERY_COVER",
            "expected_action_count": 2,
            "client_start_elapsed_ms": 1000,
            "interruption_flag": True,
        },
    )
    assert trl_resp.status_code == 201
    trial_id = trl_resp.json()["trial_id"]

    # Upload batch of events
    batch = {
        "events": [
            {
                "event_id": "ev_001",
                "trial_id": trial_id,
                "client_elapsed_ms": 1500,
                "event_type": "CAMERA_LOSS",
                "detector_state": "PAUSED",
                "reason_code": "FACE_LOST",
            },
            {
                "event_id": "ev_002",
                "trial_id": trial_id,
                "client_elapsed_ms": 1505,
                "event_type": "SCAN_PAUSED",
                "detector_state": "PAUSED",
                "reason_code": "FACE_LOST",
            },
            {
                "event_id": "ev_003",
                "trial_id": trial_id,
                "client_elapsed_ms": 3400,
                "event_type": "RECOVERY_RESUMED",
                "detector_state": "RECOVERY",
            },
            {
                "event_id": "ev_004",
                "trial_id": trial_id,
                "client_elapsed_ms": 5200,
                "event_type": "SELECTION_ACCEPTED",
                "detector_state": "ARMED",
                "onset_to_accept_ms": 710,
                "metadata": {"hold_duration_ms": 710, "boundary_saved": True},
            },
        ]
    }
    first = client.post(f"/api/sessions/{session_id}/events", json=batch)
    assert first.status_code == 200
    assert first.json()["accepted_count"] == 4
    assert first.json()["duplicate_count"] == 0

    # Retry identical batch -> 0 accepted, 4 duplicates (idempotent)
    retry = client.post(f"/api/sessions/{session_id}/events", json=batch)
    assert retry.status_code == 200
    assert retry.json()["accepted_count"] == 0
    assert retry.json()["duplicate_count"] == 4

    # Finish trial
    finish = client.patch(
        f"/api/trials/{trial_id}",
        json={
            "client_end_elapsed_ms": 13000,
            "intentional_attempts": 2,
            "intentional_misses": 0,
            "unintended_selections": 0,
            "recovery_errors": 0,
            "task_success": True,
        },
    )
    assert finish.status_code == 200
    assert finish.json()["task_duration_ms"] == 12000
    assert finish.json()["status"] == "COMPLETED"

    # End session
    end_resp = client.patch(f"/api/sessions/{session_id}", json={})
    assert end_resp.status_code == 200
    assert end_resp.json()["ended_at"] is not None


def test_cross_session_trial_and_timing_validation(client: TestClient) -> None:
    s1 = client.post("/api/sessions", json={"participant_id": "P-101", "detector_mode": "FIXED"}).json()["session_id"]
    s2 = client.post("/api/sessions", json={"participant_id": "P-102", "detector_mode": "FIXED"}).json()["session_id"]
    t1 = client.post(
        f"/api/sessions/{s1}/trials",
        json={"task_code": "T2", "condition_code": "A", "expected_action_count": 1, "client_start_elapsed_ms": 5000},
    ).json()["trial_id"]

    # Event on s2 referencing trial belonging to s1 must fail
    bad_ev = client.post(
        f"/api/sessions/{s2}/events",
        json={
            "events": [
                {
                    "event_id": "ev_cross",
                    "trial_id": t1,
                    "client_elapsed_ms": 5500,
                    "event_type": "SELECTION_ACCEPTED",
                    "detector_state": "ARMED",
                }
            ]
        },
    )
    assert bad_ev.status_code == 400
    assert bad_ev.json()["error"]["code"] == "INVALID_STATE"

    # End timestamp before start timestamp must fail
    bad_end = client.patch(f"/api/trials/{t1}", json={"client_end_elapsed_ms": 4000})
    assert bad_end.status_code == 400

    # Misses > attempts must fail
    bad_counts = client.patch(f"/api/trials/{t1}", json={"intentional_attempts": 2, "intentional_misses": 3})
    assert bad_counts.status_code == 422
