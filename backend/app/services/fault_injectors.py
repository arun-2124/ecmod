"""Deterministic synthetic fault injectors for 3-detector stress testing."""

from __future__ import annotations

from app.models.common import FaultType
from app.models.replay import FaultInjectionSpec, SignalFrame


def apply_fault_injections(
    frames: list[SignalFrame],
    faults: list[FaultInjectionSpec],
) -> list[SignalFrame]:
    """Apply zero or more deterministic fault overlays without mutating source frames."""
    current = [f.model_copy(deep=True) for f in frames]
    for spec in faults:
        current = _apply_single_fault(current, spec)
    return current


def _apply_single_fault(
    frames: list[SignalFrame],
    spec: FaultInjectionSpec,
) -> list[SignalFrame]:
    start = spec.start_ms
    end = spec.start_ms + spec.duration_ms
    out: list[SignalFrame] = []

    if spec.fault_type == FaultType.STALE_FRAME_JITTER:
        # Drop frames inside [start, end) to simulate a severe CPU/WebGL frame gap
        for f in frames:
            if start <= f.t_ms < end:
                continue
            copy = f.model_copy(deep=True)
            if end <= copy.t_ms <= end + 150.0:
                copy.in_fault_window = True
            out.append(copy)
        return out

    for f in frames:
        copy = f.model_copy(deep=True)
        in_span = start <= copy.t_ms <= end
        if spec.fault_type == FaultType.MID_BLINK_CAMERA_COVER and in_span:
            copy.face_detected = False
            copy.visual_quality = 0.0
            copy.in_fault_window = True
        elif spec.fault_type == FaultType.RETURN_WITH_EYES_CLOSED:
            if start <= copy.t_ms < start + spec.duration_ms * 0.45:
                copy.face_detected = False
                copy.visual_quality = 0.0
                copy.in_fault_window = True
            elif start + spec.duration_ms * 0.45 <= copy.t_ms <= end:
                # User returns with eyes still closed for >650 ms before opening
                copy.face_detected = True
                copy.ear = 0.13
                copy.blink_score = 0.88
                copy.in_fault_window = True
        elif spec.fault_type == FaultType.GLARE_LOW_LIGHT_SPIKE and in_span:
            copy.glare_ratio = 0.58
            copy.luma_mean = 248.0
            copy.visual_quality = 0.22
            copy.ear = 0.16  # Noisy landmark collapse under glare
            copy.blink_score = 0.72
            copy.in_fault_window = True
        elif spec.fault_type == FaultType.HEAD_PITCH_NOD and in_span:
            copy.head_pitch_deg = 32.0
            copy.ear = 0.17  # Looking downward mimics low EAR
            copy.blink_score = 0.35
            copy.in_fault_window = True
        elif spec.fault_type == FaultType.SCAN_BOUNDARY_BLINK:
            if start <= copy.t_ms < start + 90.0:
                copy.scan_tile_id = "TILE_WINDOW"
                copy.expected_tile_id = "TILE_WINDOW"
                copy.tile_time_remaining_ms = max(0.0, (start + 90.0) - copy.t_ms)
                copy.ear = 0.13
                copy.blink_score = 0.88
            elif start + 90.0 <= copy.t_ms <= end:
                copy.scan_tile_id = "TILE_WATER"
                copy.expected_tile_id = "TILE_WINDOW"
                copy.tile_time_remaining_ms = 1100.0
                copy.ear = 0.13
                copy.blink_score = 0.88
            elif end < copy.t_ms <= end + 150.0:
                copy.scan_tile_id = "TILE_WATER"
                copy.tile_time_remaining_ms = 950.0
        out.append(copy)
    return out
