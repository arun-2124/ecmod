"""Tests for Latin-square protocols, atomic offline sync, privacy firewall, exports, and admin auth."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_latin_square_counterbalanced_protocols(client: TestClient) -> None:
    labels: list[str] = []
    for i in range(6):
        resp = client.post("/api/protocols/assign", json={"participant_id": f"P-BAL-{i:02d}"})
        assert resp.status_code == 201
        labels.append(resp.json()["order_label"])

    # All 6 permutations assigned once -> perfectly balanced
    assert len(set(labels)) == 6

    # Re-requesting existing participant is idempotent
    same = client.post("/api/protocols/assign", json={"participant_id": "P-BAL-00"})
    assert same.json()["order_label"] == labels[0]

    # Balance summary reflects balanced state
    res = client.get("/api/results").json()
    assert res["protocol_balance"]["total_assigned_participants"] == 6
    assert res["protocol_balance"]["is_balanced"] is True


def test_atomic_offline_sync_bundle_idempotency_and_rollback(client: TestClient) -> None:
    bundle = {
        "calibration_profiles": [
            {
                "profile_id": "off_prof_1",
                "participant_id": "P-OFF1",
                "profile_version": 1,
                "gesture_type": "LONG_BLINK",
                "onset_threshold": 0.19,
                "release_threshold": 0.24,
                "hold_ms": 650,
                "baseline_neutral_median": 0.30,
                "separability_score": 0.88,
                "overlap_ratio": 0.02,
                "verdict": "STRONG",
                "recommended_action": "keep_gesture",
            }
        ],
        "sessions": [
            {
                "session_id": "off_ses_1",
                "participant_id": "P-OFF1",
                "profile_id": "off_prof_1",
                "detector_mode": "CALIBRATED_RECOVERY",
                "gesture_type": "LONG_BLINK",
                "scan_interval_ms": 1200,
            }
        ],
        "trials": [
            {
                "trial_id": "off_trl_1",
                "session_id": "off_ses_1",
                "task_code": "T2",
                "condition_code": "C_OFFLINE",
                "expected_action_count": 1,
                "client_start_elapsed_ms": 0,
                "finish_update": {
                    "client_end_elapsed_ms": 9500,
                    "intentional_attempts": 1,
                    "task_success": True,
                },
            }
        ],
        "event_batches": [
            {
                "session_id": "off_ses_1",
                "events": [
                    {
                        "event_id": "off_ev_1",
                        "trial_id": "off_trl_1",
                        "client_elapsed_ms": 4200,
                        "event_type": "SELECTION_ACCEPTED",
                        "detector_state": "ARMED",
                        "onset_to_accept_ms": 710,
                    }
                ],
            }
        ],
        "reliability_windows": [
            {
                "window_id": "off_win_1",
                "session_id": "off_ses_1",
                "client_start_ms": 0,
                "client_end_ms": 10000,
                "mean_visual_quality": 0.92,
                "dropped_frame_ratio": 0.0,
                "sri_score": 95.0,
                "status": "STABLE",
            }
        ],
    }

    r1 = client.post("/api/sync/bundle", json=bundle)
    assert r1.status_code == 200
    assert r1.json()["sessions"]["accepted"] == 1
    assert r1.json()["events"]["accepted"] == 1

    # Retrying identical offline bundle produces duplicates, zero double-counts
    r2 = client.post("/api/sync/bundle", json=bundle)
    assert r2.status_code == 200
    assert r2.json()["sessions"]["duplicate"] == 1
    assert r2.json()["events"]["duplicate"] == 1

    # Malformed bundle (trial references missing session) rolls back EVERYTHING atomically
    bad_bundle = {
        "sessions": [
            {
                "session_id": "off_ses_rollback",
                "participant_id": "P-ROLL",
                "detector_mode": "FIXED",
            }
        ],
        "trials": [
            {
                "trial_id": "off_trl_bad",
                "session_id": "nonexistent_session",
                "task_code": "T1",
                "condition_code": "A",
                "expected_action_count": 0,
                "client_start_elapsed_ms": 0,
            }
        ],
    }
    r_bad = client.post("/api/sync/bundle", json=bad_bundle)
    assert r_bad.status_code == 400
    # Confirm off_ses_rollback was NOT persisted
    assert client.get("/api/sessions/off_ses_rollback/results").status_code == 404


def test_privacy_firewall_rejects_video_landmarks_drafts_and_pii(client: TestClient) -> None:
    # 1. Draft text rejected
    r_draft = client.post(
        "/api/sessions",
        json={"participant_id": "P-PRIV1", "detector_mode": "FIXED", "draft_text": "My private message"},
    )
    assert r_draft.status_code == 422
    assert r_draft.json()["error"]["code"] == "PRIVACY_VIOLATION"

    # 2. Base64 image data URI rejected
    r_img = client.post(
        "/api/phrases",
        json={
            "category": "custom",
            "en_text": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg==",
            "ta_text": "வணக்கம்",
        },
    )
    assert r_img.status_code == 422
    assert r_img.json()["error"]["code"] == "PRIVACY_VIOLATION"

    # 3. 468-point raw facial landmark array rejected
    r_mesh = client.post(
        "/api/sessions",
        json={
            "participant_id": "P-PRIV2",
            "detector_mode": "FIXED",
            "payload_vec": [[0.1, 0.2, 0.3] for _ in range(120)],
        },
    )
    assert r_mesh.status_code == 422
    assert r_mesh.json()["error"]["code"] == "PRIVACY_VIOLATION"

    # 4. Real-name / email participant_id rejected
    r_email = client.post(
        "/api/sessions",
        json={"participant_id": "alice@example.com", "detector_mode": "FIXED"},
    )
    assert r_email.status_code == 422


def test_csv_exports_audit_pack_and_production_admin_guard(
    client: TestClient,
    protected_client: TestClient,
) -> None:
    # Seed 1 real trial
    ses = client.post("/api/sessions", json={"participant_id": "P-EXP1", "detector_mode": "CALIBRATED_RECOVERY"}).json()["session_id"]
    trl = client.post(
        f"/api/sessions/{ses}/trials",
        json={"task_code": "T2", "condition_code": "C", "expected_action_count": 1, "client_start_elapsed_ms": 0},
    ).json()["trial_id"]
    client.patch(f"/api/trials/{trl}", json={"client_end_elapsed_ms": 8000, "intentional_attempts": 1, "task_success": True})

    for scope in ("summary", "trials", "events"):
        csv_resp = client.get(f"/api/export.csv?scope={scope}")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]

    pack1 = client.get("/api/export/audit-pack.json").json()
    pack2 = client.get("/api/export/audit-pack.json").json()
    assert len(pack1["integrity_sha256"]) == 64
    assert pack1["integrity_sha256"] == pack2["integrity_sha256"]
    assert len(pack1["canonical_replay_verification"]) == 6

    # Production mode blocks results/exports without admin key, allows with valid key
    assert protected_client.get("/api/results").status_code == 401
    assert protected_client.get("/api/export.csv").status_code == 401
    ok = protected_client.get("/api/results", headers={"X-Oculatch-Admin-Key": "super-secret-oculatch-key"})
    assert ok.status_code == 200
