"""Pydantic schemas for Oculatch's adaptive A-Z daily word & phrase priority database."""

from __future__ import annotations

from typing import Literal
from pydantic import Field, field_validator

from app.models.common import StrictBaseModel
from app.services.privacy_guard import assert_no_sensitive_string, validate_anonymous_participant_id


class LexiconSuggestionItem(StrictBaseModel):
    slot_index: int = Field(..., ge=1)
    entry_id: str
    entry_type: Literal["word", "phrase"]
    text: str
    ta_text: str | None = None
    first_letter: str
    category: str
    priority_score: float
    base_priority: float
    usage_count: int
    user_usage_count: int = 0
    match_reason: Literal["prefix_exact", "prefix_word_inside", "next_word_bigram", "high_frequency"]
    last_used_at: str | None = None


class LexiconSuggestResponse(StrictBaseModel):
    prefix: str
    prev_word: str | None = None
    lang: Literal["en", "ta"] = "en"
    limit: int
    participant_id: str | None = None
    freeze_during_scan: bool = True
    top_words: list[LexiconSuggestionItem]
    top_phrases: list[LexiconSuggestionItem]
    top_combined: list[LexiconSuggestionItem]


class NextWordResponse(StrictBaseModel):
    prev_word: str
    prefix: str | None = None
    lang: Literal["en", "ta"] = "en"
    limit: int
    freeze_during_scan: bool = True
    suggestions: list[LexiconSuggestionItem]


class LexiconSelectRequest(StrictBaseModel):
    entry_id: str | None = Field(default=None, min_length=3, max_length=80)
    selected_text: str | None = Field(default=None, min_length=1, max_length=160)
    entry_type: Literal["word", "phrase"] = "word"
    ta_text: str | None = Field(default=None, max_length=200)
    category: str = Field(default="daily", min_length=2, max_length=40, pattern=r"^[a-z0-9_-]+$")
    prev_word: str | None = Field(default=None, max_length=60)
    lang: Literal["en", "ta"] = "en"
    participant_id: str | None = Field(default=None, max_length=48)

    @field_validator("selected_text", "ta_text", "prev_word")
    @classmethod
    def _check_privacy(cls, value: str | None) -> str | None:
        if value is not None:
            return assert_no_sensitive_string(value, "lexicon_text")
        return value

    @field_validator("participant_id")
    @classmethod
    def _check_participant(cls, value: str | None) -> str | None:
        if value is not None:
            return validate_anonymous_participant_id(value)
        return value


class LexiconSelectResponse(StrictBaseModel):
    entry_id: str
    entry_type: Literal["word", "phrase"]
    text: str
    ta_text: str | None = None
    usage_count: int
    user_usage_count: int
    new_priority_score: float
    bigram_updated: str | None = None
    created_new_entry: bool = False
    last_used_at: str


class LexiconLearnSequenceRequest(StrictBaseModel):
    tokens: list[str] = Field(..., min_length=1, max_length=24)
    ta_text: str | None = Field(default=None, max_length=200)
    category: str = Field(default="daily", min_length=2, max_length=40, pattern=r"^[a-z0-9_-]+$")
    lang: Literal["en", "ta"] = "en"
    participant_id: str | None = Field(default=None, max_length=48)
    save_as_phrase: bool = True

    @field_validator("tokens")
    @classmethod
    def _check_tokens(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for token in values:
            t = assert_no_sensitive_string(token.strip(), "token")
            if t:
                cleaned.append(t)
        if not cleaned:
            raise ValueError("tokens must contain at least one non-empty word.")
        return cleaned

    @field_validator("ta_text")
    @classmethod
    def _check_ta_privacy(cls, value: str | None) -> str | None:
        if value is not None:
            return assert_no_sensitive_string(value, "ta_text")
        return value

    @field_validator("participant_id")
    @classmethod
    def _check_participant(cls, value: str | None) -> str | None:
        if value is not None:
            return validate_anonymous_participant_id(value)
        return value


class LexiconLearnSequenceResponse(StrictBaseModel):
    learned_words: list[str]
    learned_phrase: str | None = None
    learned_bigrams: list[str]
    participant_id: str | None = None


class LexiconStatsResponse(StrictBaseModel):
    lang: Literal["en", "ta"]
    total_words: int
    total_phrases: int
    total_bigrams: int
    alphabet_word_counts: dict[str, int]
    top_prioritized_words: list[LexiconSuggestionItem]
    top_prioritized_phrases: list[LexiconSuggestionItem]
