# Oculatch — Shared Frontend/Backend API Contract

**Base URL (local):** `http://127.0.0.1:8000`
**Interactive OpenAPI / Swagger UI:** `http://127.0.0.1:8000/docs`
**Privacy Rule (Enforced on Every Request):** Never send raw webcam frames, base64 images, 468-point facial landmark arrays, user draft text, emails, phone numbers, or real names. Violating requests are rejected with HTTP `422` (`error.code = "PRIVACY_VIOLATION"`).

---

## Uniform Error Envelope
All 4xx/5xx responses return:
```json
{
  "error": {
    "code": "PRIVACY_VIOLATION | VALIDATION_ERROR | NOT_FOUND | CONFLICT | INVALID_STATE | UNAUTHORIZED",
    "message": "Actionable message",
    "details": [],
    "request_id": "req_..."
  }
}
```

## Endpoint Reference

### 1. System & Bilingual Language
* `GET /api/health` — Returns service health, version, active phrase count, canonical trace count, and supported enums.
* `GET /api/phrases?lang=en|ta|both&category=&sort=default|frequency` — Returns English/Tamil phrases with `display_text`, `bilingual_gloss`, `selection_count`, and `freeze_during_scan: true`.
* `POST /api/phrases` — Create custom preset phrase (`category`, `en_text`, `ta_text`, `sort_order`).
* `PATCH /api/phrases/{phrase_id}` — Edit phrase fields or active status.
* `DELETE /api/phrases/{phrase_id}?hard=false` — Soft-delete (default) or hard-delete preset phrase.
* `POST /api/phrases/{phrase_id}/usage` — Increment anonymous preset counter for frequency re-ranking.
* `GET /api/tamil-matrix` — Returns the 247-letter frequency-ordered 2-step Tamil *Uyir-Mei* scanning matrix (`uyir_vowels`, `aytham`, `mei_groups`, `uyir_mei_expansions`, `control_cells`).

### 2. Calibration & Environment Adaptation
* `POST /api/calibration/analyze` — Input: `participant_id?`, `gesture_type`, `ordinary_samples` (≥15 scalars), `deliberate_samples` (≥3 scalars), `deliberate_durations_ms?`, `persist`. Output: `onset_threshold`, `release_threshold`, `hold_ms`, `separability_score`, `cohens_d`, `overlap_ratio`, `verdict` (`STRONG|BORDERLINE|OVERLAP`), `recommended_action`, `histogram` (10 bins).
* `GET /api/calibration/profiles/{participant_id}` — List versioned anonymous calibration profiles.
* `POST /api/adaptation/evaluate` — Input: numeric visual quality sub-metrics (`luma_mean`, `contrast_std`, `glare_ratio`, `left_right_luma_diff`, `landmark_stability`, `face_detected`, `brow_landmarks_clear`, `sustained_low_quality_sec`, `available_modalities`). Output: `tier` (`TIER_0_OPTIMAL` .. `TIER_3_HARDWARE_FALLBACK`), `allow_vision_commands`, `recommended_modality`, `recommended_gesture`, `enable_low_light_enhancement`, `visual_quality` breakdown.

### 3. Evaluation Lifecycle, Counterbalanced Protocols & Offline Sync
* `POST /api/protocols/assign` — Assigns balanced Latin-square condition order (`ABC`, `BCA`, `CAB`, `ACB`, `CBA`, `BAC`) for `participant_id`.
* `GET /api/protocols/{participant_id}` — Returns assigned condition order and required (`T1`–`T4`) / supplementary (`T5`–`T7`) task completion progress.
* `POST /api/sessions` — Create anonymous evaluation session (`detector_mode`: `FIXED | CALIBRATED | CALIBRATED_RECOVERY`, `is_synthetic`: default `false`).
* `PATCH /api/sessions/{session_id}` — End session (`ended_at`) or update `lighting_condition`.
* `POST /api/sessions/{session_id}/trials` — Start scripted trial (`task_code`: `T1`..`T7`).
* `PATCH /api/trials/{trial_id}` — Finish/annotate trial with observer counts (`intentional_attempts`, `intentional_misses`, `unintended_selections`, `recovery_errors`, `boundary_errors`, `boundary_saves`, `speech_repair_count`, `task_success`, `status`, `outcome_reason`).
* `POST /api/sessions/{session_id}/events` — Upload batched events (`events[]`, each with unique client `event_id`). Safe to retry on network failure (`accepted_count`, `duplicate_count`).
* `POST /api/sync/bundle` — Atomic offline outbox sync reconciling `calibration_profiles`, `sessions`, `trials`, `event_batches`, and `reliability_windows` in one transaction.

### 4. Reliability Watchdog, Pacing, Results & Exports
* `POST /api/sessions/{session_id}/telemetry` — Submit 10–30 s numeric quality window → returns `sri_score` (0–100), `baseline_drift_pct`, `status` (`STABLE | ADVISORY | RECALIBRATION_RECOMMENDED | SWITCH_MODALITY`).
* `GET /api/sessions/{session_id}/reliability` — Session SRI timeline and drift summary.
* `GET /api/sessions/{session_id}/pacing-recommendation` — Evidence-based scan-speed/pause suggestion (`requires_user_approval: true`).
* `GET /api/results?mode=all|FIXED|CALIBRATED|CALIBRATED_RECOVERY&include_synthetic=false` — Aggregate per-condition comparison metrics, pause-reason forensics, and protocol balance (`null` for zero denominators).
* `GET /api/sessions/{session_id}/results` — Single-session summary, event counts, aborted holds/min, draft undos/min.
* `GET /api/export.csv?scope=summary|trials|events&include_synthetic=false` — Download anonymous CSV.
* `GET /api/export/audit-pack.json?include_synthetic=false` — Verifiable JSON evaluation + canonical replay report with `integrity_sha256`.

### 5. 3-Detector Replay & Fault-Injection Lab
* `GET /api/replay/traces` — List 6 seeded canonical traces + saved anonymous traces.
* `GET /api/replay/traces/{trace_id}` — Fetch full numeric frame sequence.
* `POST /api/replay/traces` — Save an anonymous numeric signal trace.
* `POST /api/replay/simulate` — Run `FIXED`, `CALIBRATED`, and `CALIBRATED_RECOVERY` on `trace_id` or inline `frames`, optionally overlaying `faults` (`mid_blink_camera_cover`, `return_with_eyes_closed`, `stale_frame_jitter`, `glare_low_light_spike`, `head_pitch_nod`, `scan_boundary_blink`).

## Frontend Offline Integration Rules
1. Never block gesture detection, scanning, drafting, or speech synthesis on backend HTTP requests.
2. Queue unsent sessions, trials, and events in `IndexedDB` / `localStorage` with client-generated UUIDs.
3. Flush via `POST /api/sync/bundle` when `/api/health` is reachable; prune only confirmed items from the local outbox.
