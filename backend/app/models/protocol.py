"""Pydantic schemas for Counterbalanced Latin-Square Evaluation Protocols."""

from __future__ import annotations

from pydantic import Field, field_validator

from app.models.common import DetectorMode, StrictBaseModel, TaskCode
from app.services.privacy_guard import validate_anonymous_participant_id


class ProtocolAssignRequest(StrictBaseModel):
    participant_id: str = Field(..., min_length=3, max_length=48)

    @field_validator("participant_id")
    @classmethod
    def _validate_participant(cls, value: str) -> str:
        return validate_anonymous_participant_id(value)


class ConditionTaskProgress(StrictBaseModel):
    detector_mode: DetectorMode
    required_tasks: list[TaskCode]
    supplementary_tasks: list[TaskCode]
    completed_tasks: list[TaskCode]
    missing_required_tasks: list[TaskCode]
    is_required_complete: bool


class ProtocolStatusResponse(StrictBaseModel):
    participant_id: str
    assigned_index: int
    condition_order: list[DetectorMode]
    order_label: str
    progress: list[ConditionTaskProgress]
    all_required_complete: bool
    created_at: str
