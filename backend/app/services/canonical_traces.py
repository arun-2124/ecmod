"""Canonical anonymized numeric signal traces seeded for Oculatch's Replay Lab."""

from __future__ import annotations

from typing import Any


def _make_base_frames(
    total_ms: int,
    step_ms: int = 33,
    scan_interval_ms: int = 1200,
    tiles: list[str] | None = None,
) -> list[dict[str, Any]]:
    tile_list = tiles or ["TILE_YES", "TILE_NO", "TILE_WATER", "TILE_WINDOW", "TILE_BREAK"]
    frames: list[dict[str, Any]] = []
    t = 0
    while t <= total_ms:
        tile_idx = (t // scan_interval_ms) % len(tile_list)
        rem = float(scan_interval_ms - (t % scan_interval_ms))
        frames.append(
            {
                "t_ms": float(t),
                "ear": 0.31,
                "blink_score": 0.08,
                "brow_score": 0.12,
                "head_pitch_deg": 2.0,
                "head_yaw_deg": 1.0,
                "visual_quality": 0.94,
                "luma_mean": 138.0,
                "glare_ratio": 0.02,
                "face_detected": True,
                "scan_tile_id": tile_list[tile_idx],
                "tile_time_remaining_ms": rem,
                "expected_tile_id": None,
                "in_fault_window": False,
            }
        )
        t += step_ms
    return frames


def _paint_blink(
    frames: list[dict[str, Any]],
    start_ms: float,
    duration_ms: float,
    ear: float = 0.13,
    blink_score: float = 0.88,
    expected_tile: str | None = None,
) -> None:
    end_ms = start_ms + duration_ms
    for f in frames:
        if start_ms <= f["t_ms"] <= end_ms:
            f["ear"] = ear
            f["blink_score"] = blink_score
            if expected_tile is not None:
                f["expected_tile_id"] = expected_tile


def build_canonical_traces() -> list[dict[str, Any]]:
    """Generate 6 deterministic 30Hz canonical traces matching Master Plan Tasks T1-T7."""
    # 1. T1: Ordinary blinking & downward glance (0 intentional selections expected)
    t1 = _make_base_frames(5000)
    _paint_blink(t1, 600, 180, ear=0.14, blink_score=0.82)   # Normal quick blink
    _paint_blink(t1, 1800, 220, ear=0.15, blink_score=0.78)  # Normal quick blink
    # Downward head nod looking at lower keyboard (mimics low EAR for 750ms)
    for f in t1:
        if 2800 <= f["t_ms"] <= 3600:
            f["head_pitch_deg"] = 30.0
            f["ear"] = 0.18
            f["blink_score"] = 0.30
            f["in_fault_window"] = True

    # 2. T2: Clean deliberate selection (1 intentional selection on TILE_NO)
    t2 = _make_base_frames(3200)
    _paint_blink(t2, 1300, 750, expected_tile="TILE_NO")

    # 3. T4: Mid-blink camera cover -> uncover -> resume-only gesture -> clean selection
    t4 = _make_base_frames(6500)
    # Start blink at 800ms, camera covered at 1150..1750ms
    _paint_blink(t4, 800, 700)
    for f in t4:
        if 1150 <= f["t_ms"] <= 1750:
            f["face_detected"] = False
            f["visual_quality"] = 0.0
            f["in_fault_window"] = True
    # Tracking restores at 1780ms; neutral until 2300ms; resume gesture 2300..3050ms; clean select 3800..4550ms
    _paint_blink(t4, 2300, 750)
    _paint_blink(t4, 3800, 750, expected_tile="TILE_WINDOW")

    # 4. T5: Leave frame and return with eyes closed for 800ms (0 selections expected)
    t5 = _make_base_frames(4200)
    for f in t5:
        if 600 <= f["t_ms"] <= 1200:
            f["face_detected"] = False
            f["visual_quality"] = 0.0
            f["in_fault_window"] = True
        elif 1200 < f["t_ms"] <= 2100:
            f["face_detected"] = True
            f["ear"] = 0.13
            f["blink_score"] = 0.90
            f["in_fault_window"] = True

    # 5. T6: Stale frame gap (360ms freeze) mid-hold
    t6_raw = _make_base_frames(4000)
    _paint_blink(t6_raw, 1000, 800)
    t6 = [f for f in t6_raw if not (1300 <= f["t_ms"] <= 1660)]
    for f in t6:
        if 1660 < f["t_ms"] <= 1900:
            f["in_fault_window"] = True

    # 6. T7: Scan-boundary blink (starts 75ms before TILE_YES -> TILE_NO transition) + glare spike
    t7 = _make_base_frames(5200)
    # Scan transitions at 1200ms (TILE_YES -> TILE_NO); blink starts at 1125ms for 720ms
    _paint_blink(t7, 1125, 720, expected_tile="TILE_YES")
    # Glare spike at 3000..3900ms collapsing EAR
    for f in t7:
        if 3000 <= f["t_ms"] <= 3900:
            f["glare_ratio"] = 0.55
            f["luma_mean"] = 246.0
            f["visual_quality"] = 0.24
            f["ear"] = 0.16
            f["blink_score"] = 0.70
            f["in_fault_window"] = True

    return [
        {
            "trace_id": "canon_t1_natural_and_nod",
            "label": "T1 — Natural Blinks & Downward Head Nod",
            "description": "Two ordinary short blinks plus a 30-degree downward glance; zero selections should fire.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t1,
        },
        {
            "trace_id": "canon_t2_clean_selection",
            "label": "T2 — Clean Deliberate Long Blink",
            "description": "Single clean 750ms deliberate long blink under optimal tracking; all 3 detectors should accept once.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t2,
        },
        {
            "trace_id": "canon_t4_camera_cover_recovery",
            "label": "T4 — Mid-Blink Camera Cover & Resume-Only Recovery",
            "description": "Camera covered halfway through a blink, then restored; first fresh gesture only resumes scanning, second selects.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t4,
        },
        {
            "trace_id": "canon_t5_eyes_closed_return",
            "label": "T5 — Leave Frame & Return With Eyes Closed",
            "description": "User leaves frame and re-enters with eyes held closed for 900ms; Mode C blocks selection until stable neutral.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t5,
        },
        {
            "trace_id": "canon_t6_stale_frame_gap",
            "label": "T6 — Stale Frame Watchdog (360ms Freeze Mid-Hold)",
            "description": "Simulated CPU/WebGL frame drop of 360ms mid-blink cancels pending hold and pauses scanner.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t6,
        },
        {
            "trace_id": "canon_t7_boundary_and_glare",
            "label": "T7 — Scan-Boundary Blink & Glasses Glare Spike",
            "description": "Deliberate blink begins 75ms before tile transition (onset-locked save) followed by a glare-induced EAR collapse.",
            "gesture_type": "LONG_BLINK",
            "sample_rate_hz": 30.0,
            "frames": t7,
        },
    ]
