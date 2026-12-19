from fastapi.testclient import TestClient
from public_api import app

client = TestClient(app)


def test_public_catalog():
    rows = client.get("/api/phrases").json()["phrases"]
    assert rows and all(set(row) == {"phrase_id", "en_text", "ta_text", "category", "sort_order"} for row in rows)
    assert client.get("/api/health").json() == {
        "ready": True, "active_phrases": len(rows), "storage": "browser"
    }
    assert client.get("/api/tamil-matrix").json()["uyir_mei_expansions"]


def test_only_public_reads():
    assert {route.path for route in app.routes} == {"/api/health", "/api/phrases", "/api/tamil-matrix"}
    for route in app.routes:
        assert client.post(route.path, json={}).status_code == 405
    for path in ("/api/trials", "/api/sessions", "/api/export.csv", "/docs", "/openapi.json"):
        assert client.get(path).status_code == 404
