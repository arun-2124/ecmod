"""Privacy-by-Construction Firewall for Oculatch.

Enforces Oculatch's core privacy guarantees:
- Zero webcam video / image / audio frames
- Zero raw facial landmark vectors or biometric embeddings
- Zero personal message drafts or PII (emails, phone numbers, real names)
"""

from __future__ import annotations

import re
from typing import Any

from app.errors import PrivacyViolationError

PARTICIPANT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,48}$")
UUID_OR_SLUG_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{3,80}$")
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?![A-Za-z0-9_])")
DATA_URI_PATTERN = re.compile(r"data:(?:image|audio|video)/[a-zA-Z0-9.+-]+;base64,", re.IGNORECASE)
BASE64_BLOB_PATTERN = re.compile(r"^[A-Za-z0-9+/=]{256,}$")

FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "image",
        "image_data",
        "frame",
        "raw_frame",
        "video",
        "video_frame",
        "audio",
        "audio_blob",
        "landmarks",
        "face_landmarks",
        "mesh",
        "embedding",
        "embeddings",
        "biometric",
        "draft",
        "draft_text",
        "message",
        "message_text",
        "spoken_text",
        "personal_text",
        "full_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "phone_number",
        "address",
        "ssn",
    }
)

ALLOWED_EVENT_METADATA_KEYS: frozenset[str] = frozenset(
    {
        "hold_duration_ms",
        "onset_ear",
        "release_ear",
        "blink_score",
        "brow_score",
        "head_pitch_deg",
        "head_yaw_deg",
        "luma_mean",
        "glare_ratio",
        "fps",
        "frame_gap_ms",
        "scan_cycle_index",
        "tile_index",
        "boundary_guard_triggered",
        "boundary_saved",
        "wrong_tile",
        "retry_count",
        "phrase_category",
    }
)


def validate_anonymous_participant_id(participant_id: str) -> str:
    """Validate that participant_id is an anonymous identifier (no spaces, emails, or real names)."""
    cleaned = participant_id.strip()
    if not PARTICIPANT_ID_PATTERN.match(cleaned):
        raise ValueError(
            "Privacy firewall: participant_id must be an anonymous 3-48 char alphanumeric/underscore/hyphen code."
        )
    if EMAIL_PATTERN.search(cleaned):
        raise ValueError("Privacy firewall: participant_id must not contain an email address.")
    return cleaned


def assert_no_sensitive_string(value: str, field_name: str) -> str:
    """Reject strings containing media data URIs, large base64 blobs, emails, or phone numbers."""
    if DATA_URI_PATTERN.search(value):
        raise PrivacyViolationError(
            f"Privacy firewall: raw media data URI rejected in '{field_name}'."
        )
    stripped = value.strip()
    if len(stripped) >= 256 and BASE64_BLOB_PATTERN.match(stripped):
        raise PrivacyViolationError(
            f"Privacy firewall: raw base64 media/binary payload rejected in '{field_name}'."
        )
    if EMAIL_PATTERN.search(value):
        raise PrivacyViolationError(
            f"Privacy firewall: email address PII rejected in '{field_name}'."
        )
    if PHONE_PATTERN.search(value):
        raise PrivacyViolationError(
            f"Privacy firewall: phone number PII rejected in '{field_name}'."
        )
    return value


def inspect_raw_payload(payload: Any, path: str = "$", allow_phrase_text: bool = False) -> None:
    """Recursively scan parsed JSON payloads for forbidden keys, media blobs, landmarks, or PII."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            key_lower = str(key).lower()
            if key_lower in FORBIDDEN_KEYS:
                raise PrivacyViolationError(
                    f"Privacy firewall: forbidden sensitive field '{key}' at {path}.{key}."
                )
            inspect_raw_payload(value, f"{path}.{key}", allow_phrase_text=allow_phrase_text)
    elif isinstance(payload, list):
        # Detect raw 468-point facial landmark arrays (e.g. list of >=100 [x, y, z] coordinate tuples)
        if len(payload) >= 100 and all(
            isinstance(item, (list, tuple))
            and 2 <= len(item) <= 4
            and all(isinstance(v, (int, float)) for v in item)
            for item in payload[:10]
        ):
            raise PrivacyViolationError(
                f"Privacy firewall: raw facial landmark vector array rejected at {path}."
            )
        for idx, item in enumerate(payload):
            inspect_raw_payload(item, f"{path}[{idx}]", allow_phrase_text=allow_phrase_text)
    elif isinstance(payload, str):
        assert_no_sensitive_string(payload, path)


def validate_event_metadata(metadata: dict[str, Any] | None) -> dict[str, int | float | bool | str] | None:
    """Ensure event metadata contains only whitelisted anonymous telemetry scalars."""
    if metadata is None:
        return None
    sanitized: dict[str, int | float | bool | str] = {}
    for key, value in metadata.items():
        if key not in ALLOWED_EVENT_METADATA_KEYS:
            raise ValueError(
                f"Privacy firewall: metadata key '{key}' is not in the whitelisted anonymous telemetry schema."
            )
        if isinstance(value, bool):
            sanitized[key] = value
        elif isinstance(value, (int, float)):
            sanitized[key] = value
        elif isinstance(value, str) and key == "phrase_category":
            assert_no_sensitive_string(value, f"metadata.{key}")
            if len(value) > 40:
                raise ValueError("metadata.phrase_category exceeds 40 characters.")
            sanitized[key] = value
        else:
            raise ValueError(
                f"Privacy firewall: metadata.{key} must be a numeric/boolean scalar (or short phrase_category)."
            )
    return sanitized
