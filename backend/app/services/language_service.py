"""Bilingual English/Tamil preset phrase catalogue service."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Literal

from app.db import transaction, utc_now_iso
from app.errors import ConflictError, NotFoundError
from app.models.language import (
    PhraseCreate,
    PhraseItem,
    PhraseListResponse,
    PhraseUpdate,
    PhraseUsageResponse,
)


def _row_to_phrase_item(row: sqlite3.Row, lang: Literal["en", "ta", "both"]) -> PhraseItem:
    en_text = row["en_text"]
    ta_text = row["ta_text"]
    if lang == "en":
        display_text = en_text
    elif lang == "ta":
        display_text = ta_text
    else:
        display_text = f"{en_text} — {ta_text}"

    return PhraseItem(
        phrase_id=row["phrase_id"],
        category=row["category"],
        en_text=en_text,
        ta_text=ta_text,
        display_text=display_text,
        bilingual_gloss=f"{en_text} | {ta_text}",
        sort_order=int(row["sort_order"]),
        is_active=bool(row["is_active"]),
        selection_count=int(row["selection_count"] or 0),
        last_selected_at=row["last_selected_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_phrases(
    conn: sqlite3.Connection,
    lang: Literal["en", "ta", "both"] = "both",
    category: str | None = None,
    sort: Literal["default", "frequency"] = "default",
    include_inactive: bool = False,
) -> PhraseListResponse:
    clauses: list[str] = []
    params: list[object] = []

    if not include_inactive:
        clauses.append("p.is_active = 1")
    if category:
        clauses.append("p.category = ?")
        params.append(category.strip().lower())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_sql = (
        "ORDER BY COALESCE(u.selection_count, 0) DESC, p.sort_order ASC, p.phrase_id ASC"
        if sort == "frequency"
        else "ORDER BY p.sort_order ASC, p.phrase_id ASC"
    )

    rows = conn.execute(
        f"""
        SELECT p.*, COALESCE(u.selection_count, 0) AS selection_count, u.last_selected_at
        FROM phrase_catalogue p
        LEFT JOIN phrase_usage_stats u ON p.phrase_id = u.phrase_id
        {where_sql}
        {order_sql}
        """,
        tuple(params),
    ).fetchall()

    items = [_row_to_phrase_item(row, lang) for row in rows]
    return PhraseListResponse(
        lang=lang,
        sort=sort,
        category=category,
        freeze_during_scan=True,
        count=len(items),
        phrases=items,
    )


def create_phrase(conn: sqlite3.Connection, payload: PhraseCreate) -> PhraseItem:
    phrase_id = payload.phrase_id or f"phr_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    try:
        with transaction(conn):
            conn.execute(
                """
                INSERT INTO phrase_catalogue
                    (phrase_id, category, en_text, ta_text, sort_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (phrase_id, payload.category, payload.en_text, payload.ta_text, payload.sort_order, now, now),
            )
            conn.execute(
                "INSERT INTO phrase_usage_stats (phrase_id, selection_count, last_selected_at) VALUES (?, 0, NULL)",
                (phrase_id,),
            )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Phrase '{phrase_id}' already exists.") from exc

    row = conn.execute(
        """
        SELECT p.*, COALESCE(u.selection_count, 0) AS selection_count, u.last_selected_at
        FROM phrase_catalogue p
        LEFT JOIN phrase_usage_stats u ON p.phrase_id = u.phrase_id
        WHERE p.phrase_id = ?
        """,
        (phrase_id,),
    ).fetchone()
    return _row_to_phrase_item(row, "both")


def update_phrase(conn: sqlite3.Connection, phrase_id: str, payload: PhraseUpdate) -> PhraseItem:
    existing = conn.execute(
        "SELECT phrase_id FROM phrase_catalogue WHERE phrase_id = ?",
        (phrase_id,),
    ).fetchone()
    if not existing:
        raise NotFoundError(f"Phrase '{phrase_id}' not found.")

    updates: list[str] = []
    params: list[object] = []
    if payload.category is not None:
        updates.append("category = ?")
        params.append(payload.category)
    if payload.en_text is not None:
        updates.append("en_text = ?")
        params.append(payload.en_text)
    if payload.ta_text is not None:
        updates.append("ta_text = ?")
        params.append(payload.ta_text)
    if payload.sort_order is not None:
        updates.append("sort_order = ?")
        params.append(payload.sort_order)
    if payload.is_active is not None:
        updates.append("is_active = ?")
        params.append(1 if payload.is_active else 0)

    if updates:
        updates.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(phrase_id)
        with transaction(conn):
            conn.execute(
                f"UPDATE phrase_catalogue SET {', '.join(updates)} WHERE phrase_id = ?",
                tuple(params),
            )

    row = conn.execute(
        """
        SELECT p.*, COALESCE(u.selection_count, 0) AS selection_count, u.last_selected_at
        FROM phrase_catalogue p
        LEFT JOIN phrase_usage_stats u ON p.phrase_id = u.phrase_id
        WHERE p.phrase_id = ?
        """,
        (phrase_id,),
    ).fetchone()
    return _row_to_phrase_item(row, "both")


def delete_phrase(conn: sqlite3.Connection, phrase_id: str, hard: bool = False) -> dict[str, object]:
    existing = conn.execute(
        "SELECT phrase_id FROM phrase_catalogue WHERE phrase_id = ?",
        (phrase_id,),
    ).fetchone()
    if not existing:
        raise NotFoundError(f"Phrase '{phrase_id}' not found.")

    with transaction(conn):
        if hard:
            conn.execute("DELETE FROM phrase_catalogue WHERE phrase_id = ?", (phrase_id,))
        else:
            conn.execute(
                "UPDATE phrase_catalogue SET is_active = 0, updated_at = ? WHERE phrase_id = ?",
                (utc_now_iso(), phrase_id),
            )
    return {"phrase_id": phrase_id, "deleted": True, "hard_delete": hard}


def record_phrase_usage(conn: sqlite3.Connection, phrase_id: str) -> PhraseUsageResponse:
    existing = conn.execute(
        "SELECT phrase_id FROM phrase_catalogue WHERE phrase_id = ? AND is_active = 1",
        (phrase_id,),
    ).fetchone()
    if not existing:
        raise NotFoundError(f"Active phrase '{phrase_id}' not found.")

    now = utc_now_iso()
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO phrase_usage_stats (phrase_id, selection_count, last_selected_at)
            VALUES (?, 1, ?)
            ON CONFLICT(phrase_id) DO UPDATE SET
                selection_count = selection_count + 1,
                last_selected_at = excluded.last_selected_at
            """,
            (phrase_id, now),
        )

    row = conn.execute(
        "SELECT phrase_id, selection_count, last_selected_at FROM phrase_usage_stats WHERE phrase_id = ?",
        (phrase_id,),
    ).fetchone()
    return PhraseUsageResponse(
        phrase_id=row["phrase_id"],
        selection_count=int(row["selection_count"]),
        last_selected_at=row["last_selected_at"],
    )
