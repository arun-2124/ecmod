"""Pydantic schemas for bilingual English/Tamil phrases and the 2-step Tamil Uyir-Mei matrix."""

from __future__ import annotations

from typing import Literal
from pydantic import Field, field_validator

from app.models.common import StrictBaseModel
from app.services.privacy_guard import assert_no_sensitive_string


class PhraseCreate(StrictBaseModel):
    phrase_id: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    category: str = Field(default="custom", min_length=2, max_length=40, pattern=r"^[a-z0-9_-]+$")
    en_text: str = Field(..., min_length=1, max_length=160)
    ta_text: str = Field(..., min_length=1, max_length=200)
    sort_order: int = Field(default=100, ge=0, le=10000)

    @field_validator("en_text", "ta_text")
    @classmethod
    def _check_privacy(cls, value: str) -> str:
        return assert_no_sensitive_string(value, "phrase_text")


class PhraseUpdate(StrictBaseModel):
    category: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[a-z0-9_-]+$")
    en_text: str | None = Field(default=None, min_length=1, max_length=160)
    ta_text: str | None = Field(default=None, min_length=1, max_length=200)
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None

    @field_validator("en_text", "ta_text")
    @classmethod
    def _check_privacy(cls, value: str | None) -> str | None:
        if value is not None:
            return assert_no_sensitive_string(value, "phrase_text")
        return value


class PhraseItem(StrictBaseModel):
    phrase_id: str
    category: str
    en_text: str
    ta_text: str
    display_text: str
    bilingual_gloss: str
    sort_order: int
    is_active: bool
    selection_count: int
    last_selected_at: str | None = None
    created_at: str
    updated_at: str


class PhraseListResponse(StrictBaseModel):
    lang: Literal["en", "ta", "both"]
    sort: Literal["default", "frequency"]
    category: str | None
    freeze_during_scan: bool = True
    count: int
    phrases: list[PhraseItem]


class PhraseUsageResponse(StrictBaseModel):
    phrase_id: str
    selection_count: int
    last_selected_at: str


class TamilCell(StrictBaseModel):
    cell_id: str
    glyph: str
    transliteration: str
    kind: Literal["uyir", "mei_base", "uyir_mei", "pulli", "aytham", "control"]


class TamilConsonantGroup(StrictBaseModel):
    group_id: str
    label_en: str
    label_ta: str
    priority_rank: int
    base_consonants: list[TamilCell]


class TamilMatrixResponse(StrictBaseModel):
    script: str = "Tamil"
    unicode_block: str = "U+0B80..U+0BFF"
    layout_strategy: str = "frequency_ordered_two_step_uyir_mei"
    total_standard_letters: int = 247
    uyir_vowels: list[TamilCell]
    aytham: TamilCell
    mei_groups: list[TamilConsonantGroup]
    uyir_mei_expansions: dict[str, list[TamilCell]]
    control_cells: list[TamilCell]
