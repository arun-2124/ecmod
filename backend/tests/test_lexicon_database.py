"""Automated tests for Oculatch's adaptive A-Z daily word/phrase priority database."""

from __future__ import annotations

import string
from fastapi.testclient import TestClient


def test_all_26_alphabets_seeded_and_stats(client: TestClient) -> None:
    resp = client.get("/api/lexicon/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_words"] >= 140
    assert data["total_phrases"] >= 60
    assert data["total_bigrams"] >= 60
    for letter in string.ascii_uppercase:
        assert letter in data["alphabet_word_counts"], f"Missing seeded daily words for letter {letter}"
        assert data["alphabet_word_counts"][letter] >= 4


def test_alphabet_a_and_o_return_top_4_daily_words_and_phrases(client: TestClient) -> None:
    # Give just 'A' -> top 4 daily words starting with A + matching phrases like 'I need apple'
    resp_a = client.get("/api/lexicon/alphabet/A")
    assert resp_a.status_code == 200
    body_a = resp_a.json()
    assert body_a["limit"] == 4
    assert body_a["freeze_during_scan"] is True
    assert len(body_a["top_words"]) == 4
    assert [w["slot_index"] for w in body_a["top_words"]] == [1, 2, 3, 4]
    assert all(w["text"].upper().startswith("A") for w in body_a["top_words"])
    assert body_a["top_words"][0]["text"] == "Apple"
    assert any("apple" in p["text"].lower() for p in body_a["top_phrases"])

    # Give 'O' -> 'Open' and 'Open the window' appear at the top
    resp_o = client.get("/api/lexicon/suggest", params={"prefix": "O", "limit": 4})
    assert resp_o.status_code == 200
    body_o = resp_o.json()
    assert body_o["top_words"][0]["text"] == "Open"
    assert body_o["top_phrases"][0]["text"] == "Open the window"


def test_word_by_word_next_word_prediction(client: TestClient) -> None:
    # Building 'Open the window' word by word
    r1 = client.get("/api/lexicon/next-word", params={"prev_word": "Open", "limit": 4})
    assert r1.status_code == 200
    words1 = [item["text"].lower() for item in r1.json()["suggestions"]]
    assert "the" in words1 and "window" in words1

    r2 = client.get("/api/lexicon/next-word", params={"prev_word": "the", "limit": 4})
    assert r2.status_code == 200
    words2 = [item["text"].lower() for item in r2.json()["suggestions"]]
    assert words2[0] == "window"

    # Building 'I need apple' word by word with next-letter filter 'A'
    r3 = client.get("/api/lexicon/next-word", params={"prev_word": "need", "prefix": "a", "limit": 4})
    assert r3.status_code == 200
    words3 = [item["text"].lower() for item in r3.json()["suggestions"]]
    assert words3[0] == "apple"


def test_automatic_priority_promotion_on_repeated_selection(client: TestClient) -> None:
    # Before usage, 'Again' (base_priority 84) is NOT #1 for letter 'A'
    before = client.get("/api/lexicon/alphabet/A", params={"limit": 4}).json()
    assert before["top_words"][0]["text"] == "Apple"
    assert before["top_words"][0]["text"] != "Again"

    # User repeatedly selects 'Again' -> database automatically promotes it to #1!
    for _ in range(3):
        sel = client.post(
            "/api/lexicon/select",
            json={"selected_text": "Again", "entry_type": "word", "participant_id": "P_AUTO_01"},
        )
        assert sel.status_code == 200
        assert sel.json()["text"] == "Again"

    after = client.get(
        "/api/lexicon/alphabet/A",
        params={"limit": 4, "participant_id": "P_AUTO_01"},
    ).json()
    assert after["top_words"][0]["text"] == "Again"
    assert after["top_words"][0]["user_usage_count"] == 3


def test_learn_new_word_by_word_sentence_and_bigrams(client: TestClient) -> None:
    # Teach a brand-new word + sequence not in the seed file
    resp = client.post(
        "/api/lexicon/learn",
        json={
            "tokens": ["I", "need", "avocado"],
            "ta_text": "எனக்கு அவகேடோ வேண்டும்",
            "category": "food",
            "participant_id": "P_LEARN_01",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["learned_phrase"] == "I need avocado"
    assert "i -> need" in data["learned_bigrams"]
    assert "need -> avocado" in data["learned_bigrams"]

    # Prefix 'av' now immediately finds 'avocado' and phrase 'I need avocado'
    sug = client.get("/api/lexicon/suggest", params={"prefix": "av", "limit": 4}).json()
    assert sug["top_words"][0]["text"].lower() == "avocado"
    assert any(p["text"] == "I need avocado" for p in sug["top_phrases"])


def test_lexicon_enforces_privacy_firewall(client: TestClient) -> None:
    bad = client.post(
        "/api/lexicon/select",
        json={"selected_text": "contact john@example.com now"},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "PRIVACY_VIOLATION"
