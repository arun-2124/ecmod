"""SQLite database initialization, connection management, and atomic transactions."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import DATA_DIR

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS participants (
    participant_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS participant_protocols (
    participant_id TEXT PRIMARY KEY REFERENCES participants(participant_id) ON DELETE CASCADE,
    condition_order_json TEXT NOT NULL,
    assigned_index INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calibration_profiles (
    profile_id TEXT PRIMARY KEY,
    participant_id TEXT NOT NULL REFERENCES participants(participant_id) ON DELETE CASCADE,
    profile_version INTEGER NOT NULL CHECK (profile_version >= 1),
    gesture_type TEXT NOT NULL CHECK (gesture_type IN ('LONG_BLINK', 'EYEBROW_RAISE', 'MOUTH_OPEN', 'KEYBOARD_SWITCH')),
    onset_threshold REAL NOT NULL,
    release_threshold REAL NOT NULL,
    hold_ms INTEGER NOT NULL CHECK (hold_ms BETWEEN 200 AND 2500),
    hold_max_ms INTEGER NOT NULL DEFAULT 2500 CHECK (hold_max_ms BETWEEN 600 AND 6000),
    stale_gap_ms INTEGER NOT NULL DEFAULT 220 CHECK (stale_gap_ms BETWEEN 80 AND 1000),
    stable_neutral_ms INTEGER NOT NULL DEFAULT 200 CHECK (stable_neutral_ms BETWEEN 50 AND 1500),
    baseline_neutral_median REAL NOT NULL,
    separability_score REAL NOT NULL CHECK (separability_score BETWEEN 0.0 AND 1.0),
    cohens_d REAL,
    overlap_ratio REAL NOT NULL CHECK (overlap_ratio BETWEEN 0.0 AND 1.0),
    verdict TEXT NOT NULL CHECK (verdict IN ('STRONG', 'BORDERLINE', 'OVERLAP')),
    recommended_action TEXT NOT NULL CHECK (recommended_action IN ('keep_gesture', 'retry_calibration', 'try_eyebrow_raise', 'use_keyboard_switch')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    participant_id TEXT NOT NULL REFERENCES participants(participant_id) ON DELETE RESTRICT,
    profile_id TEXT REFERENCES calibration_profiles(profile_id) ON DELETE SET NULL,
    detector_mode TEXT NOT NULL CHECK (detector_mode IN ('FIXED', 'CALIBRATED', 'CALIBRATED_RECOVERY')),
    gesture_type TEXT NOT NULL CHECK (gesture_type IN ('LONG_BLINK', 'EYEBROW_RAISE', 'MOUTH_OPEN', 'KEYBOARD_SWITCH')),
    input_modality TEXT NOT NULL DEFAULT 'WEBCAM' CHECK (input_modality IN ('WEBCAM', 'KEYBOARD', 'EXTERNAL_SWITCH', 'MULTIMODAL')),
    scan_interval_ms INTEGER NOT NULL CHECK (scan_interval_ms BETWEEN 400 AND 4000),
    profile_version INTEGER NOT NULL DEFAULT 1 CHECK (profile_version >= 1),
    is_synthetic INTEGER NOT NULL DEFAULT 0 CHECK (is_synthetic IN (0, 1)),
    lighting_condition TEXT NOT NULL DEFAULT 'NORMAL',
    started_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS trials (
    trial_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    task_code TEXT NOT NULL CHECK (task_code IN ('T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7')),
    condition_code TEXT NOT NULL,
    client_start_elapsed_ms INTEGER NOT NULL CHECK (client_start_elapsed_ms >= 0),
    client_end_elapsed_ms INTEGER CHECK (client_end_elapsed_ms IS NULL OR client_end_elapsed_ms >= client_start_elapsed_ms),
    expected_action_count INTEGER NOT NULL CHECK (expected_action_count >= 0),
    intentional_attempts INTEGER NOT NULL DEFAULT 0 CHECK (intentional_attempts >= 0),
    intentional_misses INTEGER NOT NULL DEFAULT 0 CHECK (intentional_misses >= 0),
    unintended_selections INTEGER NOT NULL DEFAULT 0 CHECK (unintended_selections >= 0),
    recovery_errors INTEGER NOT NULL DEFAULT 0 CHECK (recovery_errors >= 0),
    boundary_errors INTEGER NOT NULL DEFAULT 0 CHECK (boundary_errors >= 0),
    boundary_saves INTEGER NOT NULL DEFAULT 0 CHECK (boundary_saves >= 0),
    speech_repair_count INTEGER NOT NULL DEFAULT 0 CHECK (speech_repair_count >= 0),
    task_duration_ms INTEGER CHECK (task_duration_ms IS NULL OR task_duration_ms >= 0),
    task_success INTEGER CHECK (task_success IS NULL OR task_success IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED', 'ABORTED')),
    interruption_flag INTEGER NOT NULL DEFAULT 0 CHECK (interruption_flag IN (0, 1)),
    outcome_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    trial_id TEXT REFERENCES trials(trial_id) ON DELETE CASCADE,
    client_elapsed_ms INTEGER NOT NULL CHECK (client_elapsed_ms >= 0),
    event_type TEXT NOT NULL,
    detector_state TEXT NOT NULL,
    reason_code TEXT,
    onset_to_accept_ms INTEGER CHECK (onset_to_accept_ms IS NULL OR onset_to_accept_ms >= 0),
    boundary_offset_ms INTEGER CHECK (boundary_offset_ms IS NULL OR boundary_offset_ms >= 0),
    visual_quality REAL CHECK (visual_quality IS NULL OR (visual_quality >= 0.0 AND visual_quality <= 1.0)),
    metadata_json TEXT,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reliability_windows (
    window_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    client_start_ms INTEGER NOT NULL CHECK (client_start_ms >= 0),
    client_end_ms INTEGER NOT NULL CHECK (client_end_ms >= client_start_ms),
    median_neutral_ear REAL,
    mean_visual_quality REAL NOT NULL CHECK (mean_visual_quality BETWEEN 0.0 AND 1.0),
    mean_luma REAL CHECK (mean_luma IS NULL OR (mean_luma >= 0.0 AND mean_luma <= 255.0)),
    glare_ratio REAL CHECK (glare_ratio IS NULL OR (glare_ratio >= 0.0 AND glare_ratio <= 1.0)),
    dropped_frame_ratio REAL NOT NULL CHECK (dropped_frame_ratio BETWEEN 0.0 AND 1.0),
    aborted_holds INTEGER NOT NULL DEFAULT 0 CHECK (aborted_holds >= 0),
    baseline_drift_pct REAL,
    sri_score REAL NOT NULL CHECK (sri_score BETWEEN 0.0 AND 100.0),
    status TEXT NOT NULL CHECK (status IN ('STABLE', 'ADVISORY', 'RECALIBRATION_RECOMMENDED', 'SWITCH_MODALITY')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signal_traces (
    trace_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    description TEXT,
    gesture_type TEXT NOT NULL DEFAULT 'LONG_BLINK',
    is_canonical INTEGER NOT NULL DEFAULT 0 CHECK (is_canonical IN (0, 1)),
    sample_rate_hz REAL NOT NULL CHECK (sample_rate_hz > 0.0),
    frame_count INTEGER NOT NULL CHECK (frame_count >= 2),
    samples_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phrase_catalogue (
    phrase_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    en_text TEXT NOT NULL,
    ta_text TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 100,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phrase_usage_stats (
    phrase_id TEXT PRIMARY KEY REFERENCES phrase_catalogue(phrase_id) ON DELETE CASCADE,
    selection_count INTEGER NOT NULL DEFAULT 0 CHECK (selection_count >= 0),
    last_selected_at TEXT
);

CREATE TABLE IF NOT EXISTS lexicon_entries (
    entry_id TEXT PRIMARY KEY,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('word', 'phrase')),
    lang TEXT NOT NULL DEFAULT 'en' CHECK (lang IN ('en', 'ta')),
    text TEXT NOT NULL,
    normalized_text TEXT NOT NULL,
    ta_text TEXT,
    first_letter TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'daily',
    base_priority REAL NOT NULL DEFAULT 50.0,
    usage_count INTEGER NOT NULL DEFAULT 0 CHECK (usage_count >= 0),
    last_used_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(entry_type, lang, normalized_text)
);

CREATE TABLE IF NOT EXISTS lexicon_user_stats (
    participant_id TEXT NOT NULL,
    entry_id TEXT NOT NULL REFERENCES lexicon_entries(entry_id) ON DELETE CASCADE,
    usage_count INTEGER NOT NULL DEFAULT 0 CHECK (usage_count >= 0),
    last_used_at TEXT,
    PRIMARY KEY (participant_id, entry_id)
);

CREATE TABLE IF NOT EXISTS lexicon_bigrams (
    prev_word TEXT NOT NULL,
    next_word TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en' CHECK (lang IN ('en', 'ta')),
    base_weight REAL NOT NULL DEFAULT 50.0,
    transition_count INTEGER NOT NULL DEFAULT 0 CHECK (transition_count >= 0),
    last_used_at TEXT,
    PRIMARY KEY (prev_word, next_word, lang)
);

CREATE INDEX IF NOT EXISTS idx_calibration_participant ON calibration_profiles (participant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_mode_synth ON sessions (detector_mode, is_synthetic);
CREATE INDEX IF NOT EXISTS idx_sessions_participant ON sessions (participant_id);
CREATE INDEX IF NOT EXISTS idx_trials_session ON trials (session_id, task_code);
CREATE INDEX IF NOT EXISTS idx_events_session_time ON events (session_id, client_elapsed_ms);
CREATE INDEX IF NOT EXISTS idx_events_trial_type ON events (trial_id, event_type);
CREATE INDEX IF NOT EXISTS idx_reliability_session ON reliability_windows (session_id, client_start_ms);
CREATE INDEX IF NOT EXISTS idx_phrases_active_order ON phrase_catalogue (is_active, sort_order);
CREATE INDEX IF NOT EXISTS idx_lexicon_prefix ON lexicon_entries (is_active, entry_type, lang, first_letter, normalized_text);
CREATE INDEX IF NOT EXISTS idx_lexicon_usage ON lexicon_entries (is_active, usage_count DESC, base_priority DESC);
CREATE INDEX IF NOT EXISTS idx_lexicon_bigrams_prev ON lexicon_bigrams (lang, prev_word, transition_count DESC, base_weight DESC);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a configured SQLite connection with explicit transaction control."""
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if str(db_path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute SQL statements inside an atomic BEGIN IMMEDIATE transaction."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise


def _seed_phrases(conn: sqlite3.Connection) -> None:
    seed_file = DATA_DIR / "seed_phrases.json"
    if not seed_file.exists():
        return
    phrases = json.loads(seed_file.read_text(encoding="utf-8"))
    now = utc_now_iso()
    with transaction(conn):
        for item in phrases:
            conn.execute(
                """
                INSERT OR IGNORE INTO phrase_catalogue
                    (phrase_id, category, en_text, ta_text, sort_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    item["phrase_id"],
                    item["category"],
                    item["en_text"],
                    item["ta_text"],
                    int(item.get("sort_order", 100)),
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO phrase_usage_stats (phrase_id, selection_count, last_selected_at)
                VALUES (?, 0, NULL)
                """,
                (item["phrase_id"],),
            )


def _seed_canonical_traces(conn: sqlite3.Connection) -> None:
    from app.services.canonical_traces import build_canonical_traces

    traces = build_canonical_traces()
    now = utc_now_iso()
    with transaction(conn):
        for trace in traces:
            conn.execute(
                """
                INSERT OR IGNORE INTO signal_traces
                    (trace_id, label, description, gesture_type, is_canonical, sample_rate_hz, frame_count, samples_json, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    trace["trace_id"],
                    trace["label"],
                    trace["description"],
                    trace["gesture_type"],
                    trace["sample_rate_hz"],
                    len(trace["frames"]),
                    json.dumps(trace["frames"]),
                    now,
                ),
            )


def _seed_lexicon(conn: sqlite3.Connection) -> None:
    seed_file = DATA_DIR / "seed_lexicon.json"
    if not seed_file.exists():
        return
    payload = json.loads(seed_file.read_text(encoding="utf-8"))
    now = utc_now_iso()
    with transaction(conn):
        for entry_type, key in (("word", "words"), ("phrase", "phrases")):
            for item in payload.get(key, []):
                raw_text = str(item["text"]).strip()
                if not raw_text:
                    continue
                norm = " ".join(raw_text.lower().split())
                first_letter = norm[0].upper()
                slug = "".join(ch if ch.isalnum() else "_" for ch in norm).strip("_")[:48]
                entry_id = f"lex_{entry_type[0]}_{slug}"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO lexicon_entries
                        (entry_id, entry_type, lang, text, normalized_text, ta_text, first_letter,
                         category, base_priority, usage_count, last_used_at, is_active, created_at, updated_at)
                    VALUES (?, ?, 'en', ?, ?, ?, ?, ?, ?, 0, NULL, 1, ?, ?)
                    """,
                    (
                        entry_id,
                        entry_type,
                        raw_text,
                        norm,
                        item.get("ta_text"),
                        first_letter,
                        str(item.get("category", "daily")),
                        float(item.get("base_priority", 60.0)),
                        now,
                        now,
                    ),
                )
        for bg in payload.get("bigrams", []):
            prev_w = str(bg["prev_word"]).strip().lower()
            next_w = str(bg["next_word"]).strip().lower()
            if not prev_w or not next_w:
                continue
            conn.execute(
                """
                INSERT OR IGNORE INTO lexicon_bigrams
                    (prev_word, next_word, lang, base_weight, transition_count, last_used_at)
                VALUES (?, ?, 'en', ?, 0, NULL)
                """,
                (prev_w, next_w, float(bg.get("base_weight", 60.0))),
            )


def init_db(db_path: Path) -> None:
    """Create schema and idempotently seed bilingual phrases, A-Z lexicon, and canonical replay traces."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _seed_phrases(conn)
        _seed_lexicon(conn)
        _seed_canonical_traces(conn)
    finally:
        conn.close()
