"""Pydantic schemas for atomic offline-first outbox synchronization."""

from __future__ import annotations

from pydantic import Field, field_validator

from app.models.common import (
    CalibrationVerdict,
    GestureType,
    RecommendedAction,
    ReliabilityStatus,
    StrictBaseModel,
)
from app.models.evaluation import EventRecord, SessionCreate, TrialCreate, TrialUpdate
from app.services.privacy_guard import UUID_OR_SLUG_PATTERN, validate_anonymous_participant_id


class OfflineCalibrationProfileItem(StrictBaseModel):
    profile_id: str = Field(..., min_length=3, max_length=80)
    participant_id: str = Field(..., min_length=3, max_length=48)
    profile_version: int = Field(default=1, ge=1)
    gesture_type: GestureType
    onset_threshold: float
    release_threshold: float
    hold_ms: int = Field(..., ge=200, le=2500)
    hold_max_ms: int = Field(default=2500, ge=600, le=6000)
    stale_gap_ms: int = Field(default=220, ge=80, le=1000)
    stable_neutral_ms: int = Field(default=200, ge=50, le=1500)
    baseline_neutral_median: float
    separability_score: float = Field(..., ge=0.0, le=1.0)
    cohens_d: float | None = None
    overlap_ratio: float = Field(..., ge=0.0, le=1.0)
    verdict: CalibrationVerdict
    recommended_action: RecommendedAction
    created_at: str | None = None

    @field_validator("participant_id")
    @classmethod
    def _validate_participant(cls, value: str) -> str:
        return validate_anonymous_participant_id(value)

    @field_validator("profile_id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        if not UUID_OR_SLUG_PATTERN.match(value):
            raise ValueError("profile_id must match ^[A-Za-z0-9_.:-]{3,80}$.")
        return value


class OfflineTrialBundleItem(TrialCreate):
    trial_id: str = Field(..., min_length=3, max_length=80)
    session_id: str = Field(..., min_length=3, max_length=80)
    finish_update: TrialUpdate | None = None


class OfflineSessionEventsItem(StrictBaseModel):
    session_id: str = Field(..., min_length=3, max_length=80)
    events: list[EventRecord] = Field(..., min_length=1, max_length=500)


class OfflineReliabilityWindowItem(StrictBaseModel):
    window_id: str = Field(..., min_length=3, max_length=80)
    session_id: str = Field(..., min_length=3, max_length=80)
    client_start_ms: int = Field(..., ge=0)
    client_end_ms: int = Field(..., ge=0)
    median_neutral_ear: float | None = Field(default=None, ge=0.0, le=1.0)
    mean_visual_quality: float = Field(..., ge=0.0, le=1.0)
    mean_luma: float | None = Field(default=None, ge=0.0, le=255.0)
    glare_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    dropped_frame_ratio: float = Field(..., ge=0.0, le=1.0)
    aborted_holds: int = Field(default=0, ge=0)
    baseline_drift_pct: float | None = None
    sri_score: float = Field(..., ge=0.0, le=100.0)
    status: ReliabilityStatus


class SyncBundleRequest(StrictBaseModel):
    calibration_profiles: list[OfflineCalibrationProfileItem] = Field(default_factory=list, max_length=50)
    sessions: list[SessionCreate] = Field(default_factory=list, max_length=50)
    trials: list[OfflineTrialBundleItem] = Field(default_factory=list, max_length=200)
    event_batches: list[OfflineSessionEventsItem] = Field(default_factory=list, max_length=50)
    reliability_windows: list[OfflineReliabilityWindowItem] = Field(default_factory=list, max_length=200)


class SyncEntityReceipt(StrictBaseModel):
    accepted: int = 0
    duplicate: int = 0
    updated: int = 0


class SyncBundleResponse(StrictBaseModel):
    synced_at: str
    calibration_profiles: SyncEntityReceipt
    sessions: SyncEntityReceipt
    trials: SyncEntityReceipt
    events: SyncEntityReceipt
    reliability_windows: SyncEntityReceipt
