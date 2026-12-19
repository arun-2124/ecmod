"""Hand-calculated metric verification and synthetic-vs-real data isolation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_hand_calculated_metrics_and_zero_denominators(client: TestClient) -> None:
    # Mode A (FIXED): 1 participant, 1 real session, 2 trials:
    # Trial 1 (SUCCESS): 12,000 ms, attempts=6, misses=1, unintended=2, recovery_errors=1
    # Trial 2 (FAILED):  18,000 ms, attempts=4, misses=1, unintended=1, recovery_errors=2
    # Totals:
    #   exposure = 30,000 ms = 0.5000 min
    #   unintended = 3 -> unintended/min = 3 / 0.5 = 6.0
    #   attempts = 10, misses = 2 -> miss_rate_pct = 20.0%
    #   successful = 1 / 2 attempted -> task_success_pct = 50.0%
    #   median successful time = 12000.0 ms (failed trial excluded from median!)
    #   response delays on SELECTION_ACCEPTED = [680, 720, 860] -> median = 720.0 ms
    #   recovery_errors = 3
    s_fixed = client.post(
        "/api/sessions",
        json={"participant_id": "P-MET1", "detector_mode": "FIXED", "is_synthetic": False},
    ).json()["session_id"]

    t1 = client.post(
        f"/api/sessions/{s_fixed}/trials",
        json={"task_code": "T2", "condition_code": "A", "expected_action_count": 2, "client_start_elapsed_ms": 0},
    ).json()["trial_id"]
    client.patch(
        f"/api/trials/{t1}",
        json={
            "client_end_elapsed_ms": 12000,
            "intentional_attempts": 6,
            "intentional_misses": 1,
            "unintended_selections": 2,
            "recovery_errors": 1,
            "task_success": True,
            "status": "COMPLETED",
        },
    )

    t2 = client.post(
        f"/api/sessions/{s_fixed}/trials",
        json={"task_code": "T4", "condition_code": "A", "expected_action_count": 2, "client_start_elapsed_ms": 15000},
    ).json()["trial_id"]
    client.patch(
        f"/api/trials/{t2}",
        json={
            "client_end_elapsed_ms": 33000,
            "intentional_attempts": 4,
            "intentional_misses": 1,
            "unintended_selections": 1,
            "recovery_errors": 2,
            "task_success": False,
            "status": "FAILED",
            "outcome_reason": "CAMERA_COVER_MISFIRE",
        },
    )

    client.post(
        f"/api/sessions/{s_fixed}/events",
        json={
            "events": [
                {
                    "event_id": "m_ev_1",
                    "trial_id": t1,
                    "client_elapsed_ms": 2000,
                    "event_type": "SELECTION_ACCEPTED",
                    "detector_state": "ARMED",
                    "onset_to_accept_ms": 680,
                },
                {
                    "event_id": "m_ev_2",
                    "trial_id": t1,
                    "client_elapsed_ms": 5000,
                    "event_type": "SELECTION_ACCEPTED",
                    "detector_state": "ARMED",
                    "onset_to_accept_ms": 720,
                },
                {
                    "event_id": "m_ev_3",
                    "trial_id": t2,
                    "client_elapsed_ms": 20000,
                    "event_type": "SELECTION_ACCEPTED",
                    "detector_state": "ARMED",
                    "onset_to_accept_ms": 860,
                },
                {
                    "event_id": "m_ev_4",
                    "trial_id": t2,
                    "client_elapsed_ms": 22000,
                    "event_type": "SCAN_PAUSED",
                    "detector_state": "PAUSED",
                    "reason_code": "FACE_LOST",
                },
            ]
        },
    )

    # Also add a SYNTHETIC session under CALIBRATED_RECOVERY to verify isolation!
    s_synth = client.post(
        "/api/sessions",
        json={"participant_id": "P-SYNTH", "detector_mode": "CALIBRATED_RECOVERY", "is_synthetic": True},
    ).json()["session_id"]
    ts = client.post(
        f"/api/sessions/{s_synth}/trials",
        json={"task_code": "T2", "condition_code": "C", "expected_action_count": 1, "client_start_elapsed_ms": 0},
    ).json()["trial_id"]
    client.patch(
        f"/api/trials/{ts}",
        json={"client_end_elapsed_ms": 60000, "intentional_attempts": 5, "task_success": True},
    )

    # Query real-only results (default include_synthetic=false)
    res = client.get("/api/results?mode=all").json()
    by_mode = {c["detector_mode"]: c for c in res["conditions"]}

    fixed = by_mode["FIXED"]
    assert fixed["participants"] == 1
    assert fixed["attempted_trials"] == 2
    assert fixed["successful_trials"] == 1
    assert fixed["failed_trials"] == 1
    assert fixed["exposure_minutes"] == 0.5
    assert fixed["unintended_actions_per_min"] == 6.0
    assert fixed["miss_rate_pct"] == 20.0
    assert fixed["task_success_pct"] == 50.0
    assert fixed["median_successful_time_ms"] == 12000.0
    assert fixed["median_response_delay_ms"] == 720.0
    assert fixed["recovery_errors"] == 3
    assert fixed["pause_reason_breakdown"] == {"FACE_LOST": 1}

    # CALIBRATED has 0 trials -> zero-denominator metrics MUST be None (null), never 0.0
    cal = by_mode["CALIBRATED"]
    assert cal["attempted_trials"] == 0
    assert cal["unintended_actions_per_min"] is None
    assert cal["miss_rate_pct"] is None
    assert cal["task_success_pct"] is None
    assert cal["median_successful_time_ms"] is None
    assert cal["median_response_delay_ms"] is None

    # Synthetic session excluded from default results
    rec_real = by_mode["CALIBRATED_RECOVERY"]
    assert rec_real["sessions"] == 0

    # Explicitly including synthetic exposes it
    res_all = client.get("/api/results?mode=CALIBRATED_RECOVERY&include_synthetic=true").json()
    assert res_all["conditions"][0]["sessions"] == 1
    assert res_all["conditions"][0]["exposure_minutes"] == 1.0
