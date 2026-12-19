"""Pydantic schemas for anonymous signal traces, fault injection, and 3-detector replay simulation."""

from __future__ import annotations

from pydantic import Field, field_validator, model_validator

from app.models.common import (
    BoundaryPolicy,
    DetectorMode,
    DetectorState,
    EventType,
    FaultType,
    GestureType,
    PauseReasonCode,
    StrictBaseModel,
)
from app.services.privacy_guard import UUID_OR_SLUG_PATTERN, assert_no_sensitive_string


class SignalFrame(StrictBaseModel):
    t_ms: float = Field(..., ge=0.0)
    ear: float = Field(..., ge=0.0, le=1.0)
    blink_score: float | None = Field(default=None, ge=0.0, le=1.0)
    brow_score: float | None = Field(default=None, ge=0.0, le=1.0)
    head_pitch_deg: float = Field(default=0.0, ge=-90.0, le=90.0)
    head_yaw_deg: float = Field(default=0.0, ge=-90.0, le=90.0)
    visual_quality: float = Field(default=0.92, ge=0.0, le=1.0)
    luma_mean: float = Field(default=135.0, ge=0.0, le=255.0)
    glare_ratio: float = Field(default=0.02, ge=0.0, le=1.0)
    face_detected: bool = True
    scan_tile_id: str | None = Field(default=None, max_length=48)
    tile_time_remaining_ms: float | None = Field(default=None, ge=0.0, le=10000.0)
    # Optional ground-truth marker for canonical benchmark traces (not used by detectors!)
    expected_tile_id: str | None = Field(default=None, max_length=48)
    in_fault_window: bool = False


class DetectorConfig(StrictBaseModel):
    gesture_type: GestureType = GestureType.LONG_BLINK
    # Mode A (FIXED) defaults
    fixed_ear_threshold: float = Field(default=0.22, ge=0.05, le=0.5)
    fixed_hold_ms: int = Field(default=600, ge=200, le=2500)
    # Mode B & C calibrated hysteresis defaults
    onset_threshold: float = Field(default=0.19, ge=0.05, le=0.95)
    release_threshold: float = Field(default=0.24, ge=0.05, le=0.95)
    blink_onset_threshold: float = Field(default=0.55, ge=0.1, le=0.95)
    hold_ms: int = Field(default=650, ge=200, le=2500)
    hold_max_ms: int = Field(default=2500, ge=600, le=6000)
    stale_gap_ms: int = Field(default=220, ge=80, le=1000)
    stable_neutral_ms: int = Field(default=200, ge=50, le=1500)
    # Mode C multi-signal quality gate defaults
    min_visual_quality: float = Field(default=0.55, ge=0.1, le=0.95)
    max_pitch_deg: float = Field(default=22.0, ge=5.0, le=60.0)
    max_yaw_deg: float = Field(default=25.0, ge=5.0, le=60.0)
    max_glare_ratio: float = Field(default=0.25, ge=0.05, le=0.95)
    luma_min: float = Field(default=35.0, ge=0.0, le=150.0)
    luma_max: float = Field(default=235.0, ge=150.0, le=255.0)
    boundary_guard_ms: float = Field(default=120.0, ge=0.0, le=600.0)
    boundary_policy: BoundaryPolicy = BoundaryPolicy.LOCK_ONSET_TILE


class FaultInjectionSpec(StrictBaseModel):
    fault_type: FaultType
    start_ms: float = Field(..., ge=0.0)
    duration_ms: float = Field(default=500.0, ge=50.0, le=5000.0)


class TraceCreateRequest(StrictBaseModel):
    trace_id: str | None = Field(default=None, min_length=3, max_length=80)
    label: str = Field(..., min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    gesture_type: GestureType = GestureType.LONG_BLINK
    sample_rate_hz: float = Field(default=30.0, gt=0.0, le=240.0)
    frames: list[SignalFrame] = Field(..., min_length=2, max_length=5000)

    @field_validator("trace_id")
    @classmethod
    def _validate_id(cls, value: str | None) -> str | None:
        if value is not None and not UUID_OR_SLUG_PATTERN.match(value):
            raise ValueError("trace_id must match ^[A-Za-z0-9_.:-]{3,80}$.")
        return value

    @field_validator("label", "description")
    @classmethod
    def _check_strings(cls, value: str | None) -> str | None:
        if value is not None:
            return assert_no_sensitive_string(value, "trace_metadata")
        return value


class TraceSummary(StrictBaseModel):
    trace_id: str
    label: str
    description: str | None
    gesture_type: GestureType
    is_canonical: bool
    sample_rate_hz: float
    frame_count: int
    duration_ms: float
    created_at: str


class TraceDetail(TraceSummary):
    frames: list[SignalFrame]


class ReplayEvent(StrictBaseModel):
    t_ms: float
    event_type: EventType
    detector_state: DetectorState
    reason_code: PauseReasonCode = PauseReasonCode.NONE
    selected_tile_id: str | None = None
    release_tile_id: str | None = None
    onset_to_accept_ms: float | None = None
    boundary_saved: bool = False
    wrong_tile: bool = False
    in_fault_window: bool = False


class DetectorRunSummary(StrictBaseModel):
    detector_mode: DetectorMode
    total_frames: int
    selections_accepted: int
    selections_in_fault_window: int
    wrong_tile_selections: int
    boundary_saves: int
    recovery_resumes: int
    pauses_triggered: int
    holds_aborted: int
    gestures_ignored: int
    median_onset_to_accept_ms: float | None
    final_state: DetectorState
    events: list[ReplayEvent]


class SimulateRequest(StrictBaseModel):
    trace_id: str | None = Field(default=None, min_length=3, max_length=80)
    frames: list[SignalFrame] | None = Field(default=None, min_length=2, max_length=5000)
    config: DetectorConfig = Field(default_factory=DetectorConfig)
    faults: list[FaultInjectionSpec] = Field(default_factory=list, max_length=10)
    modes: list[DetectorMode] = Field(
        default_factory=lambda: [
            DetectorMode.FIXED,
            DetectorMode.CALIBRATED,
            DetectorMode.CALIBRATED_RECOVERY,
        ]
    )

    @model_validator(mode="after")
    def _require_trace_or_frames(self) -> "SimulateRequest":
        if not self.trace_id and not self.frames:
            raise ValueError("Either trace_id or inline frames must be provided.")
        if self.trace_id and self.frames:
            raise ValueError("Provide either trace_id or inline frames, not both.")
        return self


class SimulateResponse(StrictBaseModel):
    source_trace_id: str | None
    frame_count: int
    duration_ms: float
    injected_faults: list[FaultInjectionSpec]
    results: list[DetectorRunSummary]
