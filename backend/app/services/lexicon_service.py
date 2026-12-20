"""Adaptive A-Z daily communication lexicon & word-by-word priority ranking engine.

How automatic prioritization works:
1. Every English letter A-Z is seeded with common daily AAC words and phrases
   (e.g., 'Apple', 'Open the window', 'I need apple', 'I need water').
2. Priority score automatically adapts in real time from:
       score = base_priority
             + 18.0 * ln(1 + global_usage_count)
             + 28.0 * ln(1 + user_usage_count)
             + 24.0 * exp(-hours_since_last_use / 72.0)   # recency boost
             + context_bigram_boost                       # word-by-word prediction
             + match_bonus                                # exact prefix start bonus
3. Every selection (`POST /api/lexicon/select`) or confirmed word-by-word sequence
   (`POST /api/lexicon/learn`) updates frequencies, recency timestamps, and
   prev_word -> next_word bigrams atomically in SQLite.
"""

from __future__ import annotations

import math
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Literal

from app.db import transaction, utc_now_iso
from app.errors import InvalidStateError, NotFoundError
from app.models.lexicon import (
    LexiconLearnSequenceRequest,
    LexiconLearnSequenceResponse,
    LexiconSelectRequest,
    LexiconSelectResponse,
    LexiconStatsResponse,
    LexiconSuggestResponse,
    LexiconSuggestionItem,
    NextWordResponse,
)


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _hours_since(iso_ts: str | None) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta_hours = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
        return max(0.0, delta_hours)
    except ValueError:
        return None


def compute_priority_score(
    base_priority: float,
    global_usage: int,
    user_usage: int,
    last_used_at: str | None,
    user_last_used_at: str | None = None,
    bigram_boost: float = 0.0,
    exact_prefix_bonus: float = 0.0,
) -> float:
    """Compute transparent adaptive priority score from frequency, recency, and word context."""
    freq_boost = 18.0 * math.log1p(max(0, global_usage)) + 28.0 * math.log1p(max(0, user_usage))
    most_recent_ts = user_last_used_at or last_used_at
    hrs = _hours_since(most_recent_ts)
    recency_boost = 24.0 * math.exp(-hrs / 72.0) if hrs is not None else 0.0
    return round(base_priority + freq_boost + recency_boost + bigram_boost + exact_prefix_bonus, 3)


def _load_bigram_boosts(conn: sqlite3.Connection, prev_word: str | None, lang: str) -> dict[str, float]:
    if not prev_word:
        return {}
    norm_prev = _normalize(prev_word).split(" ")[-1]
    rows = conn.execute(
        """
        SELECT next_word, base_weight, transition_count, last_used_at
        FROM lexicon_bigrams
        WHERE lang = ? AND prev_word = ?
        """,
        (lang, norm_prev),
    ).fetchall()
    boosts: dict[str, float] = {}
    for row in rows:
        hrs = _hours_since(row["last_used_at"])
        rec = 14.0 * math.exp(-hrs / 72.0) if hrs is not None else 0.0
        boosts[row["next_word"]] = (float(row["base_weight"]) * 0.35) + (22.0 * math.log1p(int(row["transition_count"]))) + rec
    return boosts


def _fetch_user_stats(conn: sqlite3.Connection, participant_id: str | None) -> dict[str, tuple[int, str | None]]:
    if not participant_id:
        return {}
    rows = conn.execute(
        "SELECT entry_id, usage_count, last_used_at FROM lexicon_user_stats WHERE participant_id = ?",
        (participant_id,),
    ).fetchall()
    return {row["entry_id"]: (int(row["usage_count"]), row["last_used_at"]) for row in rows}


def _rank_candidates(
    rows: list[sqlite3.Row],
    prefix_norm: str,
    bigram_boosts: dict[str, float],
    user_stats: dict[str, tuple[int, str | None]],
    limit: int,
) -> list[LexiconSuggestionItem]:
    scored: list[tuple[float, str, LexiconSuggestionItem]] = []
    for row in rows:
        norm = row["normalized_text"]
        first_token = norm.split(" ")[0]
        exact_start = bool(prefix_norm) and norm.startswith(prefix_norm)
        token_match = bool(prefix_norm) and any(tok.startswith(prefix_norm) for tok in norm.split(" "))

        if prefix_norm and not (exact_start or token_match):
            continue

        bg_boost = 0.0
        if row["entry_type"] == "word":
            bg_boost = bigram_boosts.get(norm, 0.0)
        else:
            # Phrases whose leading word or matched token follows prev_word also get a context lift
            bg_boost = max(
                bigram_boosts.get(first_token, 0.0) * 0.85,
                max((bigram_boosts.get(tok, 0.0) * 0.6 for tok in norm.split(" ")), default=0.0),
            )

        u_count, u_last = user_stats.get(row["entry_id"], (0, None))
        prefix_bonus = 12.0 if exact_start else (4.0 if token_match else 0.0)
        score = compute_priority_score(
            base_priority=float(row["base_priority"]),
            global_usage=int(row["usage_count"]),
            user_usage=u_count,
            last_used_at=row["last_used_at"],
            user_last_used_at=u_last,
            bigram_boost=bg_boost,
            exact_prefix_bonus=prefix_bonus,
        )

        if bg_boost > 0 and not prefix_norm:
            reason: Literal["prefix_exact", "prefix_word_inside", "next_word_bigram", "high_frequency"] = "next_word_bigram"
        elif exact_start:
            reason = "prefix_exact"
        elif token_match:
            reason = "prefix_word_inside"
        else:
            reason = "high_frequency"

        item = LexiconSuggestionItem(
            slot_index=1,  # Assigned after sorting
            entry_id=row["entry_id"],
            entry_type=row["entry_type"],
            text=row["text"],
            ta_text=row["ta_text"],
            first_letter=row["first_letter"],
            category=row["category"],
            priority_score=score,
            base_priority=float(row["base_priority"]),
            usage_count=int(row["usage_count"]),
            user_usage_count=u_count,
            match_reason=reason,
            last_used_at=u_last or row["last_used_at"],
        )
        scored.append((score, norm, item))

    scored.sort(key=lambda tup: (-tup[0], tup[1]))
    top: list[LexiconSuggestionItem] = []
    for idx, (_, _, item) in enumerate(scored[:limit], start=1):
        top.append(item.model_copy(update={"slot_index": idx}))
    return top


def suggest_by_prefix(
    conn: sqlite3.Connection,
    prefix: str = "",
    limit: int = 4,
    lang: Literal["en", "ta"] = "en",
    prev_word: str | None = None,
    participant_id: str | None = None,
) -> LexiconSuggestResponse:
    """Return Top-N (default 4) prioritized daily words & phrases for an alphabet/prefix."""
    prefix_norm = _normalize(prefix)
    bigram_boosts = _load_bigram_boosts(conn, prev_word, lang)
    user_stats = _fetch_user_stats(conn, participant_id)

    if prefix_norm:
        first_char = prefix_norm[0].upper()
        like_start = f"{prefix_norm}%"
        like_word_inside = f"% {prefix_norm}%"
        word_rows = conn.execute(
            """
            SELECT * FROM lexicon_entries
            WHERE is_active = 1 AND lang = ? AND entry_type = 'word'
              AND first_letter = ? AND normalized_text LIKE ?
            """,
            (lang, first_char, like_start),
        ).fetchall()
        phrase_rows = conn.execute(
            """
            SELECT * FROM lexicon_entries
            WHERE is_active = 1 AND lang = ? AND entry_type = 'phrase'
              AND (normalized_text LIKE ? OR normalized_text LIKE ?)
            """,
            (lang, like_start, like_word_inside),
        ).fetchall()
    else:
        word_rows = conn.execute(
            "SELECT * FROM lexicon_entries WHERE is_active = 1 AND lang = ? AND entry_type = 'word'",
            (lang,),
        ).fetchall()
        phrase_rows = conn.execute(
            "SELECT * FROM lexicon_entries WHERE is_active = 1 AND lang = ? AND entry_type = 'phrase'",
            (lang,),
        ).fetchall()

    top_words = _rank_candidates(word_rows, prefix_norm, bigram_boosts, user_stats, limit=limit)
    top_phrases = _rank_candidates(phrase_rows, prefix_norm, bigram_boosts, user_stats, limit=limit)
    top_combined = _rank_candidates(list(word_rows) + list(phrase_rows), prefix_norm, bigram_boosts, user_stats, limit=limit)

    return LexiconSuggestResponse(
        prefix=prefix.strip(),
        prev_word=_normalize(prev_word) if prev_word else None,
        lang=lang,
        limit=limit,
        participant_id=participant_id,
        freeze_during_scan=True,
        top_words=top_words,
        top_phrases=top_phrases,
        top_combined=top_combined,
    )


def suggest_next_words(
    conn: sqlite3.Connection,
    prev_word: str,
    prefix: str | None = None,
    limit: int = 4,
    lang: Literal["en", "ta"] = "en",
    participant_id: str | None = None,
) -> NextWordResponse:
    """Predict the Top-N most likely next words after prev_word (for word-by-word AAC typing)."""
    norm_prev = _normalize(prev_word).split(" ")[-1]
    if not norm_prev:
        raise InvalidStateError("prev_word must contain at least one non-empty word.")

    prefix_norm = _normalize(prefix) if prefix else ""
    bigram_boosts = _load_bigram_boosts(conn, norm_prev, lang)
    user_stats = _fetch_user_stats(conn, participant_id)

    if prefix_norm:
        rows = conn.execute(
            """
            SELECT * FROM lexicon_entries
            WHERE is_active = 1 AND lang = ? AND entry_type = 'word'
              AND normalized_text LIKE ?
            """,
            (lang, f"{prefix_norm}%"),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM lexicon_entries WHERE is_active = 1 AND lang = ? AND entry_type = 'word'",
            (lang,),
        ).fetchall()

    # Prefer words that actually have a bigram transition from prev_word; fall back to high-priority words
    matched_bigram_rows = [r for r in rows if r["normalized_text"] in bigram_boosts]
    candidate_pool = matched_bigram_rows if len(matched_bigram_rows) >= limit else list(rows)
    suggestions = _rank_candidates(candidate_pool, prefix_norm, bigram_boosts, user_stats, limit=limit)

    return NextWordResponse(
        prev_word=norm_prev,
        prefix=prefix.strip() if prefix else None,
        lang=lang,
        limit=limit,
        freeze_during_scan=True,
        suggestions=suggestions,
    )


def _upsert_entry_in_tx(
    conn: sqlite3.Connection,
    text: str,
    entry_type: Literal["word", "phrase"],
    lang: Literal["en", "ta"],
    ta_text: str | None,
    category: str,
    now: str,
) -> tuple[str, bool]:
    """Insert new word/phrase if absent or increment existing entry usage count inside an active transaction."""
    cleaned = " ".join(text.strip().split())
    norm = cleaned.lower()
    existing = conn.execute(
        """
        SELECT entry_id, ta_text FROM lexicon_entries
        WHERE entry_type = ? AND lang = ? AND normalized_text = ?
        """,
        (entry_type, lang, norm),
    ).fetchone()

    if existing:
        entry_id = existing["entry_id"]
        new_ta = ta_text if (ta_text and not existing["ta_text"]) else existing["ta_text"]
        conn.execute(
            """
            UPDATE lexicon_entries
            SET usage_count = usage_count + 1,
                last_used_at = ?,
                ta_text = ?,
                is_active = 1,
                updated_at = ?
            WHERE entry_id = ?
            """,
            (now, new_ta, now, entry_id),
        )
        return entry_id, False

    first_letter = norm[0].upper()
    entry_id = f"lex_{entry_type[0]}_{uuid.uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO lexicon_entries
            (entry_id, entry_type, lang, text, normalized_text, ta_text, first_letter,
             category, base_priority, usage_count, last_used_at, is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 70.0, 1, ?, 1, ?, ?)
        """,
        (entry_id, entry_type, lang, cleaned, norm, ta_text, first_letter, category, now, now, now),
    )
    return entry_id, True


def _bump_user_stat_in_tx(conn: sqlite3.Connection, participant_id: str | None, entry_id: str, now: str) -> int:
    if not participant_id:
        return 0
    conn.execute(
        """
        INSERT INTO lexicon_user_stats (participant_id, entry_id, usage_count, last_used_at)
        VALUES (?, ?, 1, ?)
        ON CONFLICT(participant_id, entry_id) DO UPDATE SET
            usage_count = usage_count + 1,
            last_used_at = excluded.last_used_at
        """,
        (participant_id, entry_id, now),
    )
    row = conn.execute(
        "SELECT usage_count FROM lexicon_user_stats WHERE participant_id = ? AND entry_id = ?",
        (participant_id, entry_id),
    ).fetchone()
    return int(row["usage_count"]) if row else 1


def _bump_bigram_in_tx(conn: sqlite3.Connection, prev_word: str, next_word: str, lang: str, now: str) -> str:
    pw = _normalize(prev_word).split(" ")[-1]
    nw = _normalize(next_word).split(" ")[0]
    conn.execute(
        """
        INSERT INTO lexicon_bigrams (prev_word, next_word, lang, base_weight, transition_count, last_used_at)
        VALUES (?, ?, ?, 60.0, 1, ?)
        ON CONFLICT(prev_word, next_word, lang) DO UPDATE SET
            transition_count = transition_count + 1,
            last_used_at = excluded.last_used_at
        """,
        (pw, nw, lang, now),
    )
    return f"{pw} -> {nw}"


def record_selection(conn: sqlite3.Connection, payload: LexiconSelectRequest) -> LexiconSelectResponse:
    """Record a word or phrase selection so Oculatch automatically learns & raises its priority."""
    if not payload.entry_id and not payload.selected_text:
        raise InvalidStateError("Provide either 'entry_id' or 'selected_text'.")

    now = utc_now_iso()
    created_new = False
    bigram_updated: str | None = None

    with transaction(conn):
        if payload.entry_id:
            row = conn.execute(
                "SELECT * FROM lexicon_entries WHERE entry_id = ?",
                (payload.entry_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Lexicon entry '{payload.entry_id}' not found.")
            entry_id = row["entry_id"]
            conn.execute(
                """
                UPDATE lexicon_entries
                SET usage_count = usage_count + 1, last_used_at = ?, updated_at = ?
                WHERE entry_id = ?
                """,
                (now, now, entry_id),
            )
        else:
            inferred_type: Literal["word", "phrase"] = (
                "phrase" if " " in payload.selected_text.strip() else payload.entry_type  # type: ignore[union-attr]
            )
            entry_id, created_new = _upsert_entry_in_tx(
                conn,
                text=payload.selected_text,  # type: ignore[arg-type]
                entry_type=inferred_type,
                lang=payload.lang,
                ta_text=payload.ta_text,
                category=payload.category,
                now=now,
            )

        user_usage = _bump_user_stat_in_tx(conn, payload.participant_id, entry_id, now)
        updated = conn.execute("SELECT * FROM lexicon_entries WHERE entry_id = ?", (entry_id,)).fetchone()

        if payload.prev_word and payload.prev_word.strip():
            bigram_updated = _bump_bigram_in_tx(conn, payload.prev_word, updated["text"], updated["lang"], now)

    new_score = compute_priority_score(
        base_priority=float(updated["base_priority"]),
        global_usage=int(updated["usage_count"]),
        user_usage=user_usage,
        last_used_at=updated["last_used_at"],
        user_last_used_at=now if payload.participant_id else None,
    )

    return LexiconSelectResponse(
        entry_id=updated["entry_id"],
        entry_type=updated["entry_type"],
        text=updated["text"],
        ta_text=updated["ta_text"],
        usage_count=int(updated["usage_count"]),
        user_usage_count=user_usage,
        new_priority_score=new_score,
        bigram_updated=bigram_updated,
        created_new_entry=created_new,
        last_used_at=now,
    )


def learn_sequence(conn: sqlite3.Connection, payload: LexiconLearnSequenceRequest) -> LexiconLearnSequenceResponse:
    """Learn every word, consecutive word-by-word bigram, and optional full phrase atomically."""
    now = utc_now_iso()
    learned_words: list[str] = []
    learned_bigrams: list[str] = []
    learned_phrase: str | None = None

    with transaction(conn):
        for tok in payload.tokens:
            entry_id, _ = _upsert_entry_in_tx(
                conn,
                text=tok,
                entry_type="word",
                lang=payload.lang,
                ta_text=None,
                category=payload.category,
                now=now,
            )
            _bump_user_stat_in_tx(conn, payload.participant_id, entry_id, now)
            learned_words.append(tok)

        for a, b in zip(payload.tokens, payload.tokens[1:]):
            learned_bigrams.append(_bump_bigram_in_tx(conn, a, b, payload.lang, now))

        if payload.save_as_phrase and len(payload.tokens) >= 2:
            phrase_text = " ".join(payload.tokens)
            p_id, _ = _upsert_entry_in_tx(
                conn,
                text=phrase_text,
                entry_type="phrase",
                lang=payload.lang,
                ta_text=payload.ta_text,
                category=payload.category,
                now=now,
            )
            _bump_user_stat_in_tx(conn, payload.participant_id, p_id, now)
            learned_phrase = phrase_text

    return LexiconLearnSequenceResponse(
        learned_words=learned_words,
        learned_phrase=learned_phrase,
        learned_bigrams=learned_bigrams,
        participant_id=payload.participant_id,
    )


def get_lexicon_stats(conn: sqlite3.Connection, lang: Literal["en", "ta"] = "en") -> LexiconStatsResponse:
    """Summarize A-Z word/phrase coverage and top auto-prioritized items."""
    total_words = int(
        conn.execute(
            "SELECT COUNT(*) FROM lexicon_entries WHERE is_active = 1 AND lang = ? AND entry_type = 'word'",
            (lang,),
        ).fetchone()[0]
    )
    total_phrases = int(
        conn.execute(
            "SELECT COUNT(*) FROM lexicon_entries WHERE is_active = 1 AND lang = ? AND entry_type = 'phrase'",
            (lang,),
        ).fetchone()[0]
    )
    total_bigrams = int(
        conn.execute("SELECT COUNT(*) FROM lexicon_bigrams WHERE lang = ?", (lang,)).fetchone()[0]
    )

    letter_rows = conn.execute(
        """
        SELECT first_letter, COUNT(*) AS cnt
        FROM lexicon_entries
        WHERE is_active = 1 AND lang = ? AND entry_type = 'word'
        GROUP BY first_letter
        ORDER BY first_letter ASC
        """,
        (lang,),
    ).fetchall()
    alphabet_counts = {row["first_letter"]: int(row["cnt"]) for row in letter_rows}

    top = suggest_by_prefix(conn, prefix="", limit=10, lang=lang)
    return LexiconStatsResponse(
        lang=lang,
        total_words=total_words,
        total_phrases=total_phrases,
        total_bigrams=total_bigrams,
        alphabet_word_counts=alphabet_counts,
        top_prioritized_words=top.top_words,
        top_prioritized_phrases=top.top_phrases,
    )
