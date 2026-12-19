"""Pydantic schemas for statistical calibration separability analysis and profile persistence."""

from __future__ import annotations

from pydantic import Field, field_validator

from app.models.common import (
    CalibrationVerdict,
    GestureType,
    RecommendedAction,
    StrictBaseModel,
)
from app.services.privacy_guard import validate_anonymous_participant_id


class CalibrationAnalyzeRequest(StrictBaseModel):
    participant_id: str | None = Field(default=None, min_length=3, max_length=48)
    gesture_type: GestureType = GestureType.LONG_BLINK
    ordinary_samples: list[float] = Field(..., min_length=15, max_length=2000)
    deliberate_samples: list[float] = Field(..., min_length=3, max_length=200)
    deliberate_durations_ms: list[int] | None = Field(default=None, min_length=3, max_length=50)
    persist: bool = True

    @field_validator("participant_id")
    @classmethod
    def _validate_participant(cls, value: str | None) -> str | None:
        if value is not None:
            return validate_anonymous_participant_id(value)
        return value

    @field_validator("ordinary_samples", "deliberate_samples")
    @classmethod
    def _validate_sample_bounds(cls, values: list[float]) -> list[float]:
        for v in values:
            if not (0.0 <= v <= 1.5):
                raise ValueError("Signal samples must be normalized scalar values within [0.0, 1.5].")
        return values

    @field_validator("deliberate_durations_ms")
    @classmethod
    def _validate_durations(cls, values: list[int] | None) -> list[int] | None:
        if values is not None:
            for d in values:
                if not (150 <= d <= 5000):
                    raise ValueError("Each deliberate duration must be between 150 and 5000 ms.")
        return values


class HistogramBin(StrictBaseModel):
    bin_start: float
    bin_end: float
    ordinary_count: int
    deliberate_count: int


class CalibrationProfileResponse(StrictBaseModel):
    profile_id: str
    participant_id: str
    profile_version: int
    gesture_type: GestureType
    onset_threshold: float
    release_threshold: float
    hold_ms: int
    hold_max_ms: int
    stale_gap_ms: int
    stable_neutral_ms: int
    baseline_neutral_median: float
    separability_score: float
    cohens_d: float | None
    overlap_ratio: float
    verdict: CalibrationVerdict
    recommended_action: RecommendedAction
    created_at: str


class CalibrationAnalyzeResponse(StrictBaseModel):
    profile_id: str | None
    profile_version: int | None
    gesture_type: GestureType
    polarity: str
    ordinary_median: float
    ordinary_tail_p05_or_p95: float
    deliberate_median: float
    deliberate_tail_p90_or_p10: float
    onset_threshold: float
    release_threshold: float
    hold_ms: int
    hold_max_ms: int
    stale_gap_ms: int
    stable_neutral_ms: int
    separability_score: float
    cohens_d: float | None
    overlap_ratio: float
    verdict: CalibrationVerdict
    recommended_action: RecommendedAction
    explanation: str
    histogram: list[HistogramBin]
