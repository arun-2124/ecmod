"""Shared strict Pydantic base models and domain enums for Oculatch."""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict


class StrictBaseModel(BaseModel):
    """Base model forbidding undeclared fields to enforce Privacy-by-Construction."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DetectorMode(str, Enum):
    FIXED = "FIXED"
    CALIBRATED = "CALIBRATED"
    CALIBRATED_RECOVERY = "CALIBRATED_RECOVERY"


class GestureType(str, Enum):
    LONG_BLINK = "LONG_BLINK"
    EYEBROW_RAISE = "EYEBROW_RAISE"
    MOUTH_OPEN = "MOUTH_OPEN"
    KEYBOARD_SWITCH = "KEYBOARD_SWITCH"


class InputModality(str, Enum):
    WEBCAM = "WEBCAM"
    KEYBOARD = "KEYBOARD"
    EXTERNAL_SWITCH = "EXTERNAL_SWITCH"
    MULTIMODAL = "MULTIMODAL"


class TaskCode(str, Enum):
    T1 = "T1"  # 60s natural blinking / no-action period
    T2 = "T2"  # Select & confirm quick phrase
    T3 = "T3"  # Type predefined word via row-column scanning
    T4 = "T4"  # Cover/uncover camera mid-gesture
    T5 = "T5"  # Leave frame and return with gesture held
    T6 = "T6"  # Simulate stale frames / slow frame gap mid-gesture
    T7 = "T7"  # Environmental stress (dim light, glare, posture, glasses)


class TrialStatus(str, Enum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ABORTED = "ABORTED"


class DetectorState(str, Enum):
    DISABLED = "DISABLED"
    CALIBRATION = "CALIBRATION"
    ARMED = "ARMED"
    HOLDING = "HOLDING"
    RELEASE_EVAL = "RELEASE_EVAL"
    REARMING = "REARMING"
    PAUSED = "PAUSED"
    RECOVERY = "RECOVERY"


class EventType(str, Enum):
    # Master Plan Section 5.4 Core Shared Event Vocabulary
    TRIAL_START = "TRIAL_START"
    TRIAL_END = "TRIAL_END"
    GESTURE_ONSET = "GESTURE_ONSET"
    GESTURE_IGNORED = "GESTURE_IGNORED"
    SELECTION_ACCEPTED = "SELECTION_ACCEPTED"
    CAMERA_LOSS = "CAMERA_LOSS"
    CAMERA_INVALID = "CAMERA_INVALID"
    CAMERA_RESTORED = "CAMERA_RESTORED"
    STALE_FRAMES = "STALE_FRAMES"
    SCAN_PAUSED = "SCAN_PAUSED"
    RECOVERY_RESUMED = "RECOVERY_RESUMED"
    INTENTIONAL_ATTEMPT = "INTENTIONAL_ATTEMPT"
    INTENTIONAL_MISSED = "INTENTIONAL_MISSED"
    SELECTION_UNINTENDED = "SELECTION_UNINTENDED"
    DRAFT_UNDO = "DRAFT_UNDO"
    CONFIRM_REQUEST = "CONFIRM_REQUEST"
    SPEECH_CONFIRMED = "SPEECH_CONFIRMED"
    SPEECH_ERROR = "SPEECH_ERROR"
    TASK_SUCCESS = "TASK_SUCCESS"
    TASK_FAILURE = "TASK_FAILURE"
    # Oculatch Extended Safety & Forensics Events
    BOUNDARY_AMBIGUITY_GUARDED = "BOUNDARY_AMBIGUITY_GUARDED"
    BOUNDARY_WRONG_TILE = "BOUNDARY_WRONG_TILE"
    SPEECH_REPAIR_TRIGGERED = "SPEECH_REPAIR_TRIGGERED"
    HOLD_ABORTED = "HOLD_ABORTED"
    PACING_SUGGESTED = "PACING_SUGGESTED"
    MODALITY_SWITCHED = "MODALITY_SWITCHED"


class PauseReasonCode(str, Enum):
    FACE_LOST = "FACE_LOST"
    GLARE_LOW_LIGHT = "GLARE_LOW_LIGHT"
    HEAD_PITCH = "HEAD_PITCH"
    STALE_FRAMES = "STALE_FRAMES"
    LOW_VISUAL_QUALITY = "LOW_VISUAL_QUALITY"
    MANUAL_PAUSE = "MANUAL_PAUSE"
    HOLD_TOO_SHORT = "HOLD_TOO_SHORT"
    HOLD_TOO_LONG = "HOLD_TOO_LONG"
    BOUNDARY_REJECTED = "BOUNDARY_REJECTED"
    EYES_CLOSED_ON_RETURN = "EYES_CLOSED_ON_RETURN"
    DUAL_SIGNAL_DISAGREEMENT = "DUAL_SIGNAL_DISAGREEMENT"
    NONE = "NONE"


class CalibrationVerdict(str, Enum):
    STRONG = "STRONG"
    BORDERLINE = "BORDERLINE"
    OVERLAP = "OVERLAP"


class RecommendedAction(str, Enum):
    KEEP_GESTURE = "keep_gesture"
    RETRY_CALIBRATION = "retry_calibration"
    TRY_EYEBROW_RAISE = "try_eyebrow_raise"
    USE_KEYBOARD_SWITCH = "use_keyboard_switch"


class ReliabilityStatus(str, Enum):
    STABLE = "STABLE"
    ADVISORY = "ADVISORY"
    RECALIBRATION_RECOMMENDED = "RECALIBRATION_RECOMMENDED"
    SWITCH_MODALITY = "SWITCH_MODALITY"


class AdaptationTier(str, Enum):
    TIER_0_OPTIMAL = "TIER_0_OPTIMAL"
    TIER_1_SOFT_ENHANCE = "TIER_1_SOFT_ENHANCE"
    TIER_2_MODALITY_SHIFT_PROMPT = "TIER_2_MODALITY_SHIFT_PROMPT"
    TIER_3_HARDWARE_FALLBACK = "TIER_3_HARDWARE_FALLBACK"


class BoundaryPolicy(str, Enum):
    LOCK_ONSET_TILE = "lock_onset_tile"
    REJECT_AMBIGUOUS = "reject_ambiguous"


class FaultType(str, Enum):
    MID_BLINK_CAMERA_COVER = "mid_blink_camera_cover"
    RETURN_WITH_EYES_CLOSED = "return_with_eyes_closed"
    STALE_FRAME_JITTER = "stale_frame_jitter"
    GLARE_LOW_LIGHT_SPIKE = "glare_low_light_spike"
    HEAD_PITCH_NOD = "head_pitch_nod"
    SCAN_BOUNDARY_BLINK = "scan_boundary_blink"
