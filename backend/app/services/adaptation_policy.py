"""Environment-Aware 4-Tier Adaptation Policy and Composite Visual Quality Score (VQS)."""

from __future__ import annotations

from app.models.adaptation import (
    AdaptationEvaluateRequest,
    AdaptationEvaluateResponse,
    VisualQualityBreakdown,
)
from app.models.common import AdaptationTier, GestureType, InputModality


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_visual_quality(payload: AdaptationEvaluateRequest) -> tuple[VisualQualityBreakdown, list[str]]:
    issues: list[str] = []

    if not payload.face_detected:
        issues.append("FACE_NOT_VISIBLE")
        return (
            VisualQualityBreakdown(
                composite_vqs=0.0,
                q_luma=0.0,
                q_contrast=0.0,
                q_glare=0.0,
                q_symmetry=0.0,
                q_stability=0.0,
            ),
            issues,
        )

    # 1. Luma sub-score (optimal 60..205)
    if 60.0 <= payload.luma_mean <= 205.0:
        q_luma = 1.0
    elif payload.luma_mean < 60.0:
        q_luma = _clamp01((payload.luma_mean - 15.0) / 45.0)
        issues.append("LOW_LIGHT")
    else:
        q_luma = _clamp01((250.0 - payload.luma_mean) / 45.0)
        issues.append("OVEREXPOSED")

    # 2. Contrast sub-score (std >= 32 ideal, < 18 poor)
    q_contrast = _clamp01((payload.contrast_std - 10.0) / 22.0)
    if payload.contrast_std < 18.0:
        issues.append("POOR_CONTRAST")

    # 3. Glare sub-score (glare_ratio <= 0.08 ideal, > 0.25 problematic)
    q_glare = _clamp01(1.0 - max(0.0, payload.glare_ratio - 0.05) / 0.35)
    if payload.glare_ratio > 0.25:
        issues.append("EYE_GLARE")

    # 4. Left-right lighting symmetry (diff <= 18 ideal, > 45 harsh side shadow)
    q_symmetry = _clamp01(1.0 - max(0.0, payload.left_right_luma_diff - 15.0) / 55.0)
    if payload.left_right_luma_diff > 45.0:
        issues.append("UNEVEN_SIDE_SHADOW")

    # 5. Landmark stability
    q_stability = _clamp01(payload.landmark_stability)
    if q_stability < 0.65:
        issues.append("LANDMARK_JITTER")

    composite = round(
        0.25 * q_luma
        + 0.20 * q_contrast
        + 0.20 * q_glare
        + 0.15 * q_symmetry
        + 0.20 * q_stability,
        4,
    )

    return (
        VisualQualityBreakdown(
            composite_vqs=composite,
            q_luma=round(q_luma, 4),
            q_contrast=round(q_contrast, 4),
            q_glare=round(q_glare, 4),
            q_symmetry=round(q_symmetry, 4),
            q_stability=round(q_stability, 4),
        ),
        issues,
    )


def evaluate_environment_adaptation(payload: AdaptationEvaluateRequest) -> AdaptationEvaluateResponse:
    """Map numeric environmental quality metrics to Oculatch's 4-Tier safety adaptation ladder."""
    vqs, issues = compute_visual_quality(payload)

    fallback_modality = (
        InputModality.EXTERNAL_SWITCH
        if InputModality.EXTERNAL_SWITCH in payload.available_modalities
        else InputModality.KEYBOARD
    )

    # Tier 3: Unrecoverable darkness / no face / severe sustained degradation
    if not payload.face_detected or vqs.composite_vqs < 0.35 or (
        vqs.composite_vqs < 0.55 and payload.sustained_low_quality_sec >= 15.0
    ):
        return AdaptationEvaluateResponse(
            tier=AdaptationTier.TIER_3_HARDWARE_FALLBACK,
            allow_vision_commands=False,
            recommended_modality=fallback_modality,
            recommended_gesture=GestureType.KEYBOARD_SWITCH,
            enable_low_light_enhancement=False,
            visual_quality=vqs,
            detected_issues=issues,
            guidance=(
                "Visual confidence is insufficient for safe webcam gestures. "
                f"Vision remains PAUSED; switch to {fallback_modality.value} fallback until lighting/view recovers."
            ),
        )

    # Tier 2: Moderate-poor quality or heavy eye glare while eyebrows remain readable
    if vqs.composite_vqs < 0.55 or ("EYE_GLARE" in issues and payload.current_gesture == GestureType.LONG_BLINK):
        can_use_brow = payload.brow_landmarks_clear and payload.current_gesture == GestureType.LONG_BLINK
        rec_gesture = GestureType.EYEBROW_RAISE if can_use_brow else GestureType.KEYBOARD_SWITCH
        rec_modality = InputModality.WEBCAM if can_use_brow else fallback_modality
        guidance = (
            "Eye region has glare or low visual quality while eyebrows remain clear. "
            "Pause scanning and prompt switching to Eyebrow Raise."
            if can_use_brow
            else "Visual quality below safe gate (VQS < 0.55). Pause scanning and improve lighting or use keyboard/switch."
        )
        return AdaptationEvaluateResponse(
            tier=AdaptationTier.TIER_2_MODALITY_SHIFT_PROMPT,
            allow_vision_commands=False,
            recommended_modality=rec_modality,
            recommended_gesture=rec_gesture,
            enable_low_light_enhancement="LOW_LIGHT" in issues or "POOR_CONTRAST" in issues,
            visual_quality=vqs,
            detected_issues=issues,
            guidance=guidance,
        )

    # Tier 1: Acceptable but dim/low-contrast — keep locked thresholds, enable soft enhancement
    if vqs.composite_vqs < 0.70 or "LOW_LIGHT" in issues or "POOR_CONTRAST" in issues:
        return AdaptationEvaluateResponse(
            tier=AdaptationTier.TIER_1_SOFT_ENHANCE,
            allow_vision_commands=True,
            recommended_modality=payload.current_modality,
            recommended_gesture=payload.current_gesture,
            enable_low_light_enhancement=True,
            visual_quality=vqs,
            detected_issues=issues,
            guidance=(
                "Dim or uneven lighting detected (0.55 <= VQS < 0.70). "
                "Enable gentle WebRTC exposure/contrast enhancement while keeping calibrated thresholds fixed."
            ),
        )

    # Tier 0: Optimal tracking conditions
    return AdaptationEvaluateResponse(
        tier=AdaptationTier.TIER_0_OPTIMAL,
        allow_vision_commands=True,
        recommended_modality=payload.current_modality,
        recommended_gesture=payload.current_gesture,
        enable_low_light_enhancement=False,
        visual_quality=vqs,
        detected_issues=issues,
        guidance="Visual tracking conditions are optimal for calibrated single-gesture operation.",
    )
