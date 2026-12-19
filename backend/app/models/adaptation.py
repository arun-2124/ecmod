"""Pydantic schemas for Environment-Aware Multimodal Adaptation Policy."""

from __future__ import annotations

from pydantic import Field

from app.models.common import AdaptationTier, GestureType, InputModality, StrictBaseModel


class AdaptationEvaluateRequest(StrictBaseModel):
    current_gesture: GestureType = GestureType.LONG_BLINK
    current_modality: InputModality = InputModality.WEBCAM
    luma_mean: float = Field(..., ge=0.0, le=255.0)
    contrast_std: float = Field(default=42.0, ge=0.0, le=128.0)
    glare_ratio: float = Field(default=0.02, ge=0.0, le=1.0)
    left_right_luma_diff: float = Field(default=8.0, ge=0.0, le=255.0)
    landmark_stability: float = Field(default=0.92, ge=0.0, le=1.0)
    face_detected: bool = True
    brow_landmarks_clear: bool = True
    sustained_low_quality_sec: float = Field(default=0.0, ge=0.0, le=3600.0)
    available_modalities: list[InputModality] = Field(
        default_factory=lambda: [InputModality.WEBCAM, InputModality.KEYBOARD]
    )


class VisualQualityBreakdown(StrictBaseModel):
    composite_vqs: float
    q_luma: float
    q_contrast: float
    q_glare: float
    q_symmetry: float
    q_stability: float


class AdaptationEvaluateResponse(StrictBaseModel):
    tier: AdaptationTier
    allow_vision_commands: bool
    recommended_modality: InputModality
    recommended_gesture: GestureType
    enable_low_light_enhancement: bool
    visual_quality: VisualQualityBreakdown
    detected_issues: list[str]
    guidance: str
