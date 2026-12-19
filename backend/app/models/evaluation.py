"""Pydantic schemas for anonymous evaluation sessions, trials, batched events, and results."""

from __future__ import annotations

from typing import Any
from pydantic import Field, field_validator, model_validator

from app.models.common import (
    DetectorMode,
    DetectorState,
    EventType,
    GestureType,
    InputModality,
    PauseReasonCode,
    StrictBaseModel,
    TaskCode,
    TrialStatus,
)
from app.services.privacy_guard import (
    UUID_OR_SLUG_PATTERN,
    assert_no_sensitive_string,
    validate_anonymous_participant_id,
    validate_event_metadata,
)


class SessionCreate(StrictBaseModel):
    session_id: str | None = Field(default=None, min_length=3, max_length=80)
    participant_id: str = Field(..., min_length=3, max_length=48)
    profile_id: str | None = Field(default=None, min_length=3, max_length=80)
    detector_mode: DetectorMode
    gesture_type: GestureType = GestureType.LONG_BLINK
    input_modality: InputModality = InputModality.WEBCAM
    scan_interval_ms: int = Field(default=1200, ge=400, le=4000)
    profile_version: int = Field(default=1, ge=1, le=1000)
    is_synthetic: bool = False
    lighting_condition: str = Field(default="NORMAL", min_length=2, max_length=40)

    @field_validator("participant_id")
    @classmethod
    def _validate_participant(cls, value: str) -> str:
        return validate_anonymous_participant_id(value)

    @field_validator("session_id", "profile_id")
    @classmethod
    def _validate_ids(cls, value: str | None) -> str | None:
        if value is not None and not UUID_OR_SLUG_PATTERN.match(value):
            raise ValueError("Identifier must match ^[A-Za-z0-9_.:-]{3,80}$.")
        return value

    @field_validator("lighting_condition")
    @classmethod
    def _validate_lighting(cls, value: str) -> str:
        assert_no_sensitive_string(value, "lighting_condition")
        return value.upper()


class SessionUpdate(StrictBaseModel):
    ended_at: str | None = Field(default=None, max_length=64)
    lighting_condition: str | None = Field(default=None, min_length=2, max_length=40)

    @field_validator("lighting_condition")
    @classmethod
    def _validate_lighting(cls, value: str | None) -> str | None:
        if value is not None:
            assert_no_sensitive_string(value, "lighting_condition")
            return value.upper()
        return value


class SessionResponse(StrictBaseModel):
    session_id: str
    participant_id: str
    profile_id: str | None
    detector_mode: DetectorMode
    gesture_type: GestureType
    input_modality: InputModality
    scan_interval_ms: int
    profile_version: int
    is_synthetic: bool
    lighting_condition: str
    started_at: str
    ended_at: str | None


class TrialCreate(StrictBaseModel):
    trial_id: str | None = Field(default=None, min_length=3, max_length=80)
    task_code: TaskCode
    condition_code: str = Field(..., min_length=1, max_length=48)
    expected_action_count: int = Field(..., ge=0, le=500)
    client_start_elapsed_ms: int = Field(..., ge=0)
    interruption_flag: bool = False

    @field_validator("trial_id")
    @classmethod
    def _validate_trial_id(cls, value: str | None) -> str | None:
        if value is not None and not UUID_OR_SLUG_PATTERN.match(value):
            raise ValueError("trial_id must match ^[A-Za-z0-9_.:-]{3,80}$.")
        return value

    @field_validator("condition_code")
    @classmethod
    def _validate_condition_code(cls, value: str) -> str:
        assert_no_sensitive_string(value, "condition_code")
        return value


class TrialUpdate(StrictBaseModel):
    client_end_elapsed_ms: int | None = Field(default=None, ge=0)
    task_duration_ms: int | None = Field(default=None, ge=0)
    intentional_attempts: int | None = Field(default=None, ge=0, le=5000)
    intentional_misses: int | None = Field(default=None, ge=0, le=5000)
    unintended_selections: int | None = Field(default=None, ge=0, le=5000)
    recovery_errors: int | None = Field(default=None, ge=0, le=5000)
    boundary_errors: int | None = Field(default=None, ge=0, le=5000)
    boundary_saves: int | None = Field(default=None, ge=0, le=5000)
    speech_repair_count: int | None = Field(default=None, ge=0, le=500)
    task_success: bool | None = None
    status: TrialStatus | None = None
    interruption_flag: bool | None = None
    outcome_reason: str | None = Field(default=None, max_length=120)

    @field_validator("outcome_reason")
    @classmethod
    def _validate_reason(cls, value: str | None) -> str | None:
        if value is not None:
            assert_no_sensitive_string(value, "outcome_reason")
        return value

    @model_validator(mode="after")
    def _validate_attempt_consistency(self) -> "TrialUpdate":
        if (
            self.intentional_attempts is not None
            and self.intentional_misses is not None
            and self.intentional_misses > self.intentional_attempts
        ):
            raise ValueError("intentional_misses cannot exceed intentional_attempts.")
        return self


class TrialResponse(StrictBaseModel):
    trial_id: str
    session_id: str
    task_code: TaskCode
    condition_code: str
    client_start_elapsed_ms: int
    client_end_elapsed_ms: int | None
    expected_action_count: int
    intentional_attempts: int
    intentional_misses: int
    unintended_selections: int
    recovery_errors: int
    boundary_errors: int
    boundary_saves: int
    speech_repair_count: int
    task_duration_ms: int | None
    task_success: bool | None
    status: TrialStatus
    interruption_flag: bool
    outcome_reason: str | None
    created_at: str
    updated_at: str


class EventRecord(StrictBaseModel):
    event_id: str = Field(..., min_length=3, max_length=80)
    trial_id: str | None = Field(default=None, min_length=3, max_length=80)
    client_elapsed_ms: int = Field(..., ge=0)
    event_type: EventType
    detector_state: DetectorState
    reason_code: PauseReasonCode | None = None
    onset_to_accept_ms: int | None = Field(default=None, ge=0, le=15000)
    boundary_offset_ms: int | None = Field(default=None, ge=0, le=10000)
    visual_quality: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: dict[str, Any] | None = None

    @field_validator("event_id", "trial_id")
    @classmethod
    def _validate_ids(cls, value: str | None) -> str | None:
        if value is not None and not UUID_OR_SLUG_PATTERN.match(value):
            raise ValueError("Event/trial ID must match ^[A-Za-z0-9_.:-]{3,80}$.")
        return value

    @field_validator("metadata")
    @classmethod
    def _validate_metadata(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return validate_event_metadata(value)


class EventBatchRequest(StrictBaseModel):
    events: list[EventRecord] = Field(..., min_length=1, max_length=500)


class EventBatchResponse(StrictBaseModel):
    session_id: str
    received_count: int
    accepted_count: int
    duplicate_count: int


class ConditionMetrics(StrictBaseModel):
    detector_mode: DetectorMode
    participants: int
    sessions: int
    attempted_trials: int
    completed_trials: int
    successful_trials: int
    failed_trials: int
    aborted_trials: int
    running_trials: int
    exposure_minutes: float
    intentional_attempts: int
    intentional_misses: int
    unintended_selections: int
    unintended_actions_per_min: float | None
    miss_rate_pct: float | None
    task_success_pct: float | None
    median_successful_time_ms: float | None
    median_response_delay_ms: float | None
    recovery_errors: int
    boundary_errors: int
    boundary_saves: int
    speech_repair_count: int
    pause_reason_breakdown: dict[str, int]


class ProtocolBalanceSummary(StrictBaseModel):
    total_assigned_participants: int
    permutation_counts: dict[str, int]
    is_balanced: bool


class AggregateResultsResponse(StrictBaseModel):
    include_synthetic: bool
    mode_filter: str
    generated_at: str
    conditions: list[ConditionMetrics]
    protocol_balance: ProtocolBalanceSummary


class SessionResultsResponse(StrictBaseModel):
    session: SessionResponse
    metrics: ConditionMetrics
    event_counts: dict[str, int]
    aborted_holds_per_min: float | None
    draft_undos_per_min: float | None
