"""Tests for health, CORS, bilingual phrases CRUD, frequency sorting, and Tamil Uyir-Mei matrix."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_cors(client: TestClient) -> None:
    resp = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "Oculatch"
    assert body["active_phrases"] >= 12
    assert body["canonical_traces"] == 6
    assert body["detector_modes"] == ["FIXED", "CALIBRATED", "CALIBRATED_RECOVERY"]
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "x-request-id" in resp.headers


def test_bilingual_phrases_crud_and_frequency_sort(client: TestClient) -> None:
    # Seeded bilingual phrases present
    resp = client.get("/api/phrases?lang=ta")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 12
    assert data["freeze_during_scan"] is True
    assert any(p["ta_text"] == "தயவுசெய்து ஜன்னலைத் திறக்கவும்" for p in data["phrases"])

    # Create custom phrase
    create_resp = client.post(
        "/api/phrases",
        json={
            "phrase_id": "phr_custom_fan",
            "category": "comfort",
            "en_text": "Please turn on the fan",
            "ta_text": "தயவுசெய்து மின்விசிறியை இயக்கவும்",
            "sort_order": 500,
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["phrase_id"] == "phr_custom_fan"

    # Update custom phrase
    patch_resp = client.patch("/api/phrases/phr_custom_fan", json={"sort_order": 450})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["sort_order"] == 450

    # Increment usage 5 times and verify frequency sorting elevates it to index 0
    for _ in range(5):
        u_resp = client.post("/api/phrases/phr_custom_fan/usage")
        assert u_resp.status_code == 200
    assert u_resp.json()["selection_count"] == 5

    freq_resp = client.get("/api/phrases?lang=both&sort=frequency")
    assert freq_resp.status_code == 200
    assert freq_resp.json()["phrases"][0]["phrase_id"] == "phr_custom_fan"

    # Soft delete hides it from active list
    del_resp = client.delete("/api/phrases/phr_custom_fan")
    assert del_resp.status_code == 200
    after_del = client.get("/api/phrases?lang=en").json()
    assert all(p["phrase_id"] != "phr_custom_fan" for p in after_del["phrases"])


def test_tamil_uyir_mei_matrix_completeness(client: TestClient) -> None:
    resp = client.get("/api/tamil-matrix")
    assert resp.status_code == 200
    matrix = resp.json()
    assert matrix["total_standard_letters"] == 247
    assert len(matrix["uyir_vowels"]) == 12
    assert matrix["aytham"]["glyph"] == "ஃ"

    all_consonants = [c for g in matrix["mei_groups"] for c in g["base_consonants"]]
    assert len(all_consonants) == 18

    expansions = matrix["uyir_mei_expansions"]
    assert len(expansions) == 18
    # Each consonant has 1 pulli + 12 uyir-mei + 1 back control = 14 cells
    for base_glyph, cells in expansions.items():
        assert len(cells) == 14
        assert cells[0]["kind"] == "pulli"
        assert cells[-1]["kind"] == "control"
        assert cells[-1]["transliteration"] == "back"
    # Verify exact Unicode formation for க
    ka_glyphs = [c["glyph"] for c in expansions["க"]]
    assert ka_glyphs[:5] == ["க்", "க", "கா", "கி", "கீ"]
