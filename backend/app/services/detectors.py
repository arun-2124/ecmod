"""Formal deterministic state machines for Oculatch's 3 detector modes.

Implements:
- Mode A: FIXED (baseline static EAR threshold, release-time selection, immediate re-arm on return)
- Mode B: CALIBRATED (hysteresis onset/release + rearm neutral wait, auto-resumes after tracking loss)
- Mode C: CALIBRATED_RECOVERY (multi-factor quality gate + onset-locked boundary guard +
          PAUSED -> RECOVERY resume-only state machine)
"""

from __future__ import annotations

import statistics

from app.models.common import (
    BoundaryPolicy,
    DetectorMode,
    DetectorState,
    EventType,
    GestureType,
    PauseReasonCode,
)
from app.models.replay import DetectorConfig, DetectorRunSummary, ReplayEvent, SignalFrame


def _is_gesture_active_calibrated(frame: SignalFrame, config: DetectorConfig, use_dual_signal: bool) -> bool:
    if config.gesture_type == GestureType.LONG_BLINK:
        ear_active = frame.ear <= config.onset_threshold
        if use_dual_signal and frame.blink_score is not None:
            return ear_active and (frame.blink_score >= config.blink_onset_threshold)
        return ear_active
    score = frame.brow_score if frame.brow_score is not None else (1.0 - frame.ear)
    return score >= config.onset_threshold


def _is_gesture_released_calibrated(frame: SignalFrame, config: DetectorConfig) -> bool:
    if config.gesture_type == GestureType.LONG_BLINK:
        return frame.ear >= config.release_threshold
    score = frame.brow_score if frame.brow_score is not None else (1.0 - frame.ear)
    return score <= config.release_threshold


def _check_frame_quality_mode_c(
    frame: SignalFrame,
    dt_ms: float | None,
    config: DetectorConfig,
) -> tuple[bool, PauseReasonCode, EventType | None]:
    """Multi-factor Signal Quality Gate for Mode C (CALIBRATED_RECOVERY)."""
    if not frame.face_detected:
        return False, PauseReasonCode.FACE_LOST, EventType.CAMERA_LOSS
    if dt_ms is not None and dt_ms > config.stale_gap_ms:
        return False, PauseReasonCode.STALE_FRAMES, EventType.STALE_FRAMES
    if (
        frame.glare_ratio > config.max_glare_ratio
        or frame.luma_mean < config.luma_min
        or frame.luma_mean > config.luma_max
    ):
        return False, PauseReasonCode.GLARE_LOW_LIGHT, EventType.CAMERA_INVALID
    if abs(frame.head_pitch_deg) > config.max_pitch_deg or abs(frame.head_yaw_deg) > config.max_yaw_deg:
        return False, PauseReasonCode.HEAD_PITCH, EventType.CAMERA_INVALID
    if frame.visual_quality < config.min_visual_quality:
        return False, PauseReasonCode.LOW_VISUAL_QUALITY, EventType.CAMERA_INVALID
    return True, PauseReasonCode.NONE, None


def _summarize_run(
    mode: DetectorMode,
    frames: list[SignalFrame],
    events: list[ReplayEvent],
    final_state: DetectorState,
) -> DetectorRunSummary:
    selections = [e for e in events if e.event_type == EventType.SELECTION_ACCEPTED]
    latencies = [e.onset_to_accept_ms for e in selections if e.onset_to_accept_ms is not None]
    return DetectorRunSummary(
        detector_mode=mode,
        total_frames=len(frames),
        selections_accepted=len(selections),
        selections_in_fault_window=sum(1 for e in selections if e.in_fault_window),
        wrong_tile_selections=sum(1 for e in selections if e.wrong_tile),
        boundary_saves=sum(1 for e in selections if e.boundary_saved),
        recovery_resumes=sum(1 for e in events if e.event_type == EventType.RECOVERY_RESUMED),
        pauses_triggered=sum(1 for e in events if e.event_type == EventType.SCAN_PAUSED),
        holds_aborted=sum(1 for e in events if e.event_type == EventType.HOLD_ABORTED),
        gestures_ignored=sum(1 for e in events if e.event_type == EventType.GESTURE_IGNORED),
        median_onset_to_accept_ms=round(statistics.median(latencies), 2) if latencies else None,
        final_state=final_state,
        events=events,
    )


def run_fixed_detector(frames: list[SignalFrame], config: DetectorConfig) -> DetectorRunSummary:
    """Mode A (FIXED): Static threshold, release-time tile selection, immediate re-arm on return."""
    state = DetectorState.ARMED
    events: list[ReplayEvent] = []
    onset_t_ms: float | None = None
    onset_expected_tile: str | None = None
    hold_had_fault: bool = False
    prev_t_ms: float | None = None

    for frame in frames:
        if prev_t_ms is not None and frame.t_ms <= prev_t_ms:
            continue
        prev_t_ms = frame.t_ms

        if not frame.face_detected:
            if state == DetectorState.HOLDING:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.HOLD_ABORTED,
                        detector_state=DetectorState.PAUSED,
                        reason_code=PauseReasonCode.FACE_LOST,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            if state != DetectorState.PAUSED:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.CAMERA_LOSS,
                        detector_state=DetectorState.PAUSED,
                        reason_code=PauseReasonCode.FACE_LOST,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            onset_t_ms = None
            onset_expected_tile = None
            hold_had_fault = False
            state = DetectorState.PAUSED
            continue

        # Mode A immediately re-arms on first visible frame (no neutral stability or resume gate)
        if state == DetectorState.PAUSED:
            events.append(
                ReplayEvent(
                    t_ms=frame.t_ms,
                    event_type=EventType.CAMERA_RESTORED,
                    detector_state=DetectorState.ARMED,
                    in_fault_window=frame.in_fault_window,
                )
            )
            state = DetectorState.ARMED

        active = (
            frame.ear <= config.fixed_ear_threshold
            if config.gesture_type == GestureType.LONG_BLINK
            else (frame.brow_score if frame.brow_score is not None else 1.0 - frame.ear) >= 0.55
        )

        if state == DetectorState.ARMED and active:
            onset_t_ms = frame.t_ms
            onset_expected_tile = frame.expected_tile_id
            hold_had_fault = frame.in_fault_window
            state = DetectorState.HOLDING
            events.append(
                ReplayEvent(
                    t_ms=frame.t_ms,
                    event_type=EventType.GESTURE_ONSET,
                    detector_state=state,
                    in_fault_window=frame.in_fault_window,
                )
            )
        elif state == DetectorState.HOLDING:
            if frame.in_fault_window:
                hold_had_fault = True
            if not active:
                duration = frame.t_ms - (onset_t_ms if onset_t_ms is not None else frame.t_ms)
                fault_flag = hold_had_fault or frame.in_fault_window
                if duration >= config.fixed_hold_ms:
                    # Release-time tile selection (vulnerable to scan-boundary drift)
                    selected = frame.scan_tile_id
                    wrong_tile = bool(onset_expected_tile and selected and selected != onset_expected_tile)
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.SELECTION_ACCEPTED,
                            detector_state=DetectorState.ARMED,
                            selected_tile_id=selected,
                            release_tile_id=frame.scan_tile_id,
                            onset_to_accept_ms=round(duration, 2),
                            wrong_tile=wrong_tile,
                            in_fault_window=fault_flag,
                        )
                    )
                else:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.GESTURE_IGNORED,
                            detector_state=DetectorState.ARMED,
                            reason_code=PauseReasonCode.HOLD_TOO_SHORT,
                            in_fault_window=fault_flag,
                        )
                    )
                onset_t_ms = None
                onset_expected_tile = None
                hold_had_fault = False
                state = DetectorState.ARMED

    return _summarize_run(DetectorMode.FIXED, frames, events, state)


def run_calibrated_detector(frames: list[SignalFrame], config: DetectorConfig) -> DetectorRunSummary:
    """Mode B (CALIBRATED): Personalized hysteresis + stale-frame cancel, auto-resumes without recovery barrier."""
    state = DetectorState.ARMED
    events: list[ReplayEvent] = []
    onset_t_ms: float | None = None
    onset_expected_tile: str | None = None
    hold_had_fault: bool = False
    neutral_since_ms: float | None = None
    prev_t_ms: float | None = None

    for frame in frames:
        if prev_t_ms is not None and frame.t_ms <= prev_t_ms:
            continue
        dt_ms = (frame.t_ms - prev_t_ms) if prev_t_ms is not None else None
        prev_t_ms = frame.t_ms

        stale = dt_ms is not None and dt_ms > config.stale_gap_ms
        if not frame.face_detected or stale:
            reason = PauseReasonCode.FACE_LOST if not frame.face_detected else PauseReasonCode.STALE_FRAMES
            ev_type = EventType.CAMERA_LOSS if not frame.face_detected else EventType.STALE_FRAMES
            if state == DetectorState.HOLDING:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.HOLD_ABORTED,
                        detector_state=DetectorState.PAUSED,
                        reason_code=reason,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            if state != DetectorState.PAUSED:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=ev_type,
                        detector_state=DetectorState.PAUSED,
                        reason_code=reason,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            onset_t_ms = None
            onset_expected_tile = None
            hold_had_fault = False
            neutral_since_ms = None
            state = DetectorState.PAUSED
            continue

        active = _is_gesture_active_calibrated(frame, config, use_dual_signal=False)
        released = _is_gesture_released_calibrated(frame, config)

        if state in (DetectorState.PAUSED, DetectorState.REARMING):
            if released:
                if neutral_since_ms is None:
                    neutral_since_ms = frame.t_ms
                elif frame.t_ms - neutral_since_ms >= config.stable_neutral_ms:
                    if state == DetectorState.PAUSED:
                        events.append(
                            ReplayEvent(
                                t_ms=frame.t_ms,
                                event_type=EventType.CAMERA_RESTORED,
                                detector_state=DetectorState.ARMED,
                                in_fault_window=frame.in_fault_window,
                            )
                        )
                    state = DetectorState.ARMED
                    neutral_since_ms = None
            else:
                neutral_since_ms = None
            continue

        if state == DetectorState.ARMED and active:
            onset_t_ms = frame.t_ms
            onset_expected_tile = frame.expected_tile_id
            hold_had_fault = frame.in_fault_window
            state = DetectorState.HOLDING
            events.append(
                ReplayEvent(
                    t_ms=frame.t_ms,
                    event_type=EventType.GESTURE_ONSET,
                    detector_state=state,
                    in_fault_window=frame.in_fault_window,
                )
            )
        elif state == DetectorState.HOLDING:
            if frame.in_fault_window:
                hold_had_fault = True
            duration = frame.t_ms - (onset_t_ms if onset_t_ms is not None else frame.t_ms)
            fault_flag = hold_had_fault or frame.in_fault_window
            if duration > config.hold_max_ms:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.GESTURE_IGNORED,
                        detector_state=DetectorState.REARMING,
                        reason_code=PauseReasonCode.HOLD_TOO_LONG,
                        in_fault_window=fault_flag,
                    )
                )
                onset_t_ms = None
                onset_expected_tile = None
                hold_had_fault = False
                neutral_since_ms = None
                state = DetectorState.REARMING
            elif released:
                if duration >= config.hold_ms:
                    selected = frame.scan_tile_id
                    wrong_tile = bool(onset_expected_tile and selected and selected != onset_expected_tile)
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.SELECTION_ACCEPTED,
                            detector_state=DetectorState.REARMING,
                            selected_tile_id=selected,
                            release_tile_id=frame.scan_tile_id,
                            onset_to_accept_ms=round(duration, 2),
                            wrong_tile=wrong_tile,
                            in_fault_window=fault_flag,
                        )
                    )
                    state = DetectorState.REARMING
                    neutral_since_ms = frame.t_ms
                else:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.GESTURE_IGNORED,
                            detector_state=DetectorState.ARMED,
                            reason_code=PauseReasonCode.HOLD_TOO_SHORT,
                            in_fault_window=fault_flag,
                        )
                    )
                    state = DetectorState.ARMED
                onset_t_ms = None
                onset_expected_tile = None
                hold_had_fault = False

    return _summarize_run(DetectorMode.CALIBRATED, frames, events, state)


def run_calibrated_recovery_detector(frames: list[SignalFrame], config: DetectorConfig) -> DetectorRunSummary:
    """Mode C (CALIBRATED_RECOVERY): Full Oculatch safety state machine.

    Enforces:
    1. Multi-factor Signal Quality Gate (face, stale frames, glare/luma, head pitch/yaw, VQS)
    2. Dual-signal consensus (EAR + MediaPipe blink blendshape when present)
    3. Onset-locked target capture + scan-boundary ambiguity guard
    4. Complete-gesture hysteresis + max-hold sleep guard + single-shot neutral rearm
    5. Interruption cancellation -> PAUSED -> stable neutral -> RECOVERY (resume-only, never selects) -> ARMED
    """
    state = DetectorState.ARMED
    events: list[ReplayEvent] = []
    onset_t_ms: float | None = None
    locked_tile_id: str | None = None
    onset_expected_tile: str | None = None
    hold_had_fault: bool = False
    boundary_ambiguous: bool = False
    is_recovery_hold: bool = False
    neutral_since_ms: float | None = None
    logged_eyes_closed_on_return: bool = False
    prev_t_ms: float | None = None

    for frame in frames:
        if prev_t_ms is not None and frame.t_ms <= prev_t_ms:
            continue
        dt_ms = (frame.t_ms - prev_t_ms) if prev_t_ms is not None else None
        prev_t_ms = frame.t_ms

        valid, fail_reason, fail_event_type = _check_frame_quality_mode_c(frame, dt_ms, config)
        if not valid:
            if state == DetectorState.HOLDING:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.HOLD_ABORTED,
                        detector_state=DetectorState.PAUSED,
                        reason_code=fail_reason,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            if state != DetectorState.PAUSED:
                if fail_event_type is not None:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=fail_event_type,
                            detector_state=DetectorState.PAUSED,
                            reason_code=fail_reason,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.SCAN_PAUSED,
                        detector_state=DetectorState.PAUSED,
                        reason_code=fail_reason,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            onset_t_ms = None
            locked_tile_id = None
            onset_expected_tile = None
            hold_had_fault = False
            boundary_ambiguous = False
            is_recovery_hold = False
            neutral_since_ms = None
            logged_eyes_closed_on_return = False
            state = DetectorState.PAUSED
            continue

        active = _is_gesture_active_calibrated(frame, config, use_dual_signal=True)
        released = _is_gesture_released_calibrated(frame, config)

        # PAUSED: require continuous stable neutral (gesture NOT active) before entering RECOVERY
        if state == DetectorState.PAUSED:
            if released:
                logged_eyes_closed_on_return = False
                if neutral_since_ms is None:
                    neutral_since_ms = frame.t_ms
                elif frame.t_ms - neutral_since_ms >= config.stable_neutral_ms:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.CAMERA_RESTORED,
                            detector_state=DetectorState.RECOVERY,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
                    state = DetectorState.RECOVERY
                    neutral_since_ms = None
            else:
                neutral_since_ms = None
                if active and not logged_eyes_closed_on_return:
                    logged_eyes_closed_on_return = True
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.GESTURE_IGNORED,
                            detector_state=DetectorState.PAUSED,
                            reason_code=PauseReasonCode.EYES_CLOSED_ON_RETURN,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
            continue

        # REARMING: wait for stable neutral after any completed/timed-out gesture so sustained holds never repeat
        if state == DetectorState.REARMING:
            if released:
                if neutral_since_ms is None:
                    neutral_since_ms = frame.t_ms
                elif frame.t_ms - neutral_since_ms >= config.stable_neutral_ms:
                    state = DetectorState.ARMED
                    neutral_since_ms = None
            else:
                neutral_since_ms = None
            continue

        # RECOVERY: accept onset ONLY for resume-only gesture (never locks or selects a tile)
        if state == DetectorState.RECOVERY:
            if active:
                onset_t_ms = frame.t_ms
                locked_tile_id = None
                onset_expected_tile = None
                boundary_ambiguous = False
                is_recovery_hold = True
                state = DetectorState.HOLDING
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.GESTURE_ONSET,
                        detector_state=state,
                        in_fault_window=frame.in_fault_window,
                    )
                )
            continue

        # ARMED: ready for deliberate selection gesture with onset-locked target capture
        if state == DetectorState.ARMED:
            if active:
                onset_t_ms = frame.t_ms
                locked_tile_id = frame.scan_tile_id
                onset_expected_tile = frame.expected_tile_id
                hold_had_fault = frame.in_fault_window
                is_recovery_hold = False
                boundary_ambiguous = (
                    frame.tile_time_remaining_ms is not None
                    and frame.tile_time_remaining_ms <= config.boundary_guard_ms
                )
                state = DetectorState.HOLDING
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.GESTURE_ONSET,
                        detector_state=state,
                        selected_tile_id=locked_tile_id,
                        in_fault_window=frame.in_fault_window,
                    )
                )
                if boundary_ambiguous:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.BOUNDARY_AMBIGUITY_GUARDED,
                            detector_state=state,
                            selected_tile_id=locked_tile_id,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
            continue

        # HOLDING: evaluate max-hold guard and clean release
        if state == DetectorState.HOLDING:
            if frame.in_fault_window:
                hold_had_fault = True
            fault_flag = hold_had_fault or frame.in_fault_window
            duration = frame.t_ms - (onset_t_ms if onset_t_ms is not None else frame.t_ms)
            if duration > config.hold_max_ms:
                events.append(
                    ReplayEvent(
                        t_ms=frame.t_ms,
                        event_type=EventType.GESTURE_IGNORED,
                        detector_state=DetectorState.REARMING if not is_recovery_hold else DetectorState.PAUSED,
                        reason_code=PauseReasonCode.HOLD_TOO_LONG,
                        in_fault_window=frame.in_fault_window,
                    )
                )
                onset_t_ms = None
                locked_tile_id = None
                onset_expected_tile = None
                hold_had_fault = False
                boundary_ambiguous = False
                neutral_since_ms = None
                state = DetectorState.PAUSED if is_recovery_hold else DetectorState.REARMING
                is_recovery_hold = False
                continue

            if released:
                if duration < config.hold_ms:
                    next_state = DetectorState.RECOVERY if is_recovery_hold else DetectorState.ARMED
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.GESTURE_IGNORED,
                            detector_state=next_state,
                            reason_code=PauseReasonCode.HOLD_TOO_SHORT,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
                    state = next_state
                elif is_recovery_hold:
                    # First deliberate gesture after interruption ONLY resumes scanning — never selects!
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.RECOVERY_RESUMED,
                            detector_state=DetectorState.REARMING,
                            onset_to_accept_ms=round(duration, 2),
                            in_fault_window=frame.in_fault_window,
                        )
                    )
                    state = DetectorState.REARMING
                    neutral_since_ms = frame.t_ms
                elif boundary_ambiguous and config.boundary_policy == BoundaryPolicy.REJECT_AMBIGUOUS:
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.GESTURE_IGNORED,
                            detector_state=DetectorState.REARMING,
                            reason_code=PauseReasonCode.BOUNDARY_REJECTED,
                            selected_tile_id=locked_tile_id,
                            release_tile_id=frame.scan_tile_id,
                            in_fault_window=frame.in_fault_window,
                        )
                    )
                    state = DetectorState.REARMING
                    neutral_since_ms = frame.t_ms
                else:
                    # Onset-locked target selection!
                    selected = locked_tile_id
                    boundary_saved = bool(
                        locked_tile_id is not None
                        and frame.scan_tile_id is not None
                        and locked_tile_id != frame.scan_tile_id
                    )
                    wrong_tile = bool(onset_expected_tile and selected and selected != onset_expected_tile)
                    events.append(
                        ReplayEvent(
                            t_ms=frame.t_ms,
                            event_type=EventType.SELECTION_ACCEPTED,
                            detector_state=DetectorState.REARMING,
                            selected_tile_id=selected,
                            release_tile_id=frame.scan_tile_id,
                            onset_to_accept_ms=round(duration, 2),
                            boundary_saved=boundary_saved,
                            wrong_tile=wrong_tile,
                            in_fault_window=fault_flag,
                        )
                    )
                    state = DetectorState.REARMING
                    neutral_since_ms = frame.t_ms

                onset_t_ms = None
                locked_tile_id = None
                onset_expected_tile = None
                hold_had_fault = False
                boundary_ambiguous = False
                is_recovery_hold = False

    return _summarize_run(DetectorMode.CALIBRATED_RECOVERY, frames, events, state)


def run_detector(mode: DetectorMode, frames: list[SignalFrame], config: DetectorConfig) -> DetectorRunSummary:
    if mode == DetectorMode.FIXED:
        return run_fixed_detector(frames, config)
    if mode == DetectorMode.CALIBRATED:
        return run_calibrated_detector(frames, config)
    return run_calibrated_recovery_detector(frames, config)
