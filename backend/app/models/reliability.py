"""Pydantic schemas for Session Reliability Watchdog (SRI) and Adaptive Scan-Pacing."""

from __future__ import annotations

from typing import Literal
from pydantic import Field, model_validator

from app.models.common import ReliabilityStatus, StrictBaseModel


class ReliabilityTelemetryCreate(StrictBaseModel):
    window_id: str | None = Field(default=None, min_length=3, max_length=80)
    client_start_ms: int = Field(..., ge=0)
    client_end_ms: int = Field(..., ge=0)
    median_neutral_ear: float | None = Field(default=None, ge=0.0, le=1.0)
    mean_visual_quality: float = Field(..., ge=0.0, le=1.0)
    mean_luma: float | None = Field(default=None, ge=0.0, le=255.0)
    glare_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    dropped_frame_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    aborted_holds: int = Field(default=0, ge=0, le=500)

    @model_validator(mode="after")
    def _check_window_order(self) -> "ReliabilityTelemetryCreate":
        if self.client_end_ms < self.client_start_ms:
            raise ValueError("client_end_ms must be >= client_start_ms.")
        return self


class ReliabilityWindowResponse(StrictBaseModel):
    window_id: str
    session_id: str
    client_start_ms: int
    client_end_ms: int
    median_neutral_ear: float | None
    mean_visual_quality: float
    mean_luma: float | None
    glare_ratio: float | None
    dropped_frame_ratio: float
    aborted_holds: int
    baseline_drift_pct: float | None
    sri_score: float
    status: ReliabilityStatus
    advisory_message: str
    created_at: str


class SessionReliabilitySummary(StrictBaseModel):
    session_id: str
    window_count: int
    latest_sri_score: float | None
    mean_sri_score: float | None
    max_baseline_drift_pct: float | None
    current_status: ReliabilityStatus
    consecutive_low_quality_windows: int
    windows: list[ReliabilityWindowResponse]


class PacingRecommendationResponse(StrictBaseModel):
    session_id: str
    current_scan_interval_ms: int
    recommended_scan_interval_ms: int
    current_hold_ms: int
    action: Literal["KEEP_CURRENT", "SLOW_DOWN_SCAN", "PAUSE_FOR_REST", "OPTIONAL_SPEED_UP"]
    requires_user_approval: bool = True
    observed_selections: int
    p85_onset_to_accept_ms: float | None
    recent_aborted_holds: int
    recent_draft_undos: int
    recent_boundary_wrong_tiles: int
    rationale: str
