# Oculatch — Shared Detector & State Machine Specification

This document ensures mathematical parity between Arun's real-time TypeScript detector in the browser and Sudeshna's Python replay simulator (`backend/app/services/detectors.py`).

## 1. Numeric `SignalFrame` Schema
```text
t_ms: float                   # Strictly monotonic performance.now() timestamp (ms)
ear: float                    # Normalized Eye Aspect Ratio (vertical / eye_width, 0..1)
blink_score: float | null     # MediaPipe avg(eyeBlinkLeft, eyeBlinkRight) (0..1)
brow_score: float | null      # Normalized eyebrow raise blendshape (0..1)
head_pitch_deg: float         # +downward, -upward
head_yaw_deg: float           # left/right turn
visual_quality: float         # Composite VQS in [0, 1]
luma_mean: float              # Eye-ROI brightness (0..255)
glare_ratio: float            # Fraction of saturated pixels >245 in eye-ROI (0..1)
face_detected: bool
scan_tile_id: string | null
tile_time_remaining_ms: float | null
```

## 2. Mode Comparison

| Mechanism | Mode A (`FIXED`) | Mode B (`CALIBRATED`) | Mode C (`CALIBRATED_RECOVERY`) |
| :--- | :--- | :--- | :--- |
| Thresholds | Static `ear <= 0.22`, `hold >= 600ms` | Personalized hysteresis (`onset`, `release`, `hold_ms`) | Personalized hysteresis + dual-signal (`ear` + `blink_score`) |
| Max-Hold Sleep Guard | No | Yes (`<= 2500ms`) | Yes (`<= 2500ms`) |
| Stale-Frame Watchdog | No | Yes (`dt > 220ms`) | Yes (`dt > 220ms`) |
| Multi-Factor Quality Gate | Face only | Face + stale gap | Face + stale gap + head pitch/yaw + glare/luma + `VQS >= 0.55` |
| Target Capture | Release-time tile | Release-time tile | **Onset-locked tile** + `boundary_guard_ms = 120ms` |
| Recovery After Interruption | Immediate `ARMED` on 1st face frame | Auto-`ARMED` after `200ms` neutral | **`PAUSED` → `200ms` neutral → `RECOVERY` (1st deliberate gesture resumes ONLY, never selects) → `200ms` neutral → `ARMED`** |

## 3. Canonical Parity Verification
The backend seeds 6 canonical 30 Hz traces (`GET /api/replay/traces`) covering Master Plan tasks `T1`, `T2`, `T4`, `T5`, `T6`, and `T7`. Both frontend and backend detectors should satisfy:
1. **Zero recovery leakage** across `canon_t4_camera_cover_recovery` and `canon_t5_eyes_closed_return`.
2. **Zero false triggers** across `canon_t1_natural_and_nod` and `canon_t6_stale_frame_gap`.
3. **Zero wrong-tile drift** on `canon_t7_boundary_and_glare` (`LOCK_ONSET_TILE` selects `TILE_YES`).
4. **Timestamp invariance** across 15, 30, and 60 FPS streams.
