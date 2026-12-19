"""API route for Environment-Aware Multimodal Adaptation Policy."""

from __future__ import annotations

from fastapi import APIRouter

from app.models.adaptation import AdaptationEvaluateRequest, AdaptationEvaluateResponse
from app.services.adaptation_policy import evaluate_environment_adaptation

router = APIRouter(prefix="/api/adaptation", tags=["Environment-Aware Adaptation"])


@router.post("/evaluate", response_model=AdaptationEvaluateResponse)
def post_evaluate_adaptation(payload: AdaptationEvaluateRequest) -> AdaptationEvaluateResponse:
    return evaluate_environment_adaptation(payload)
