"""
Master orchestrator endpoint: POST /api/v1/emergency

Runs the full SwiftAid pipeline (Agent 2 -> Agent 1 -> Agent 3) and returns
one combined JSON response. This is the ONLY new endpoint added on top of
the three agents' existing, untouched endpoints.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.models.emergency import EmergencyRequest, EmergencyResponse
from app.services.orchestrator import OrchestrationError, run_emergency_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["orchestrator"])


@router.post("/emergency", response_model=EmergencyResponse)
async def handle_emergency(request: EmergencyRequest) -> EmergencyResponse:
    """
    Single entry point for the SwiftAid frontend: takes a natural-language
    emergency message (+ optional patient location) and runs it through
    triage, hospital selection, and ambulance dispatch in sequence.
    """
    if request.patient_location is not None:
        logger.info(
            "[LOC-TRACE][parsed-model] patient_location received: lat=%s, lon=%s",
            request.patient_location.latitude,
            request.patient_location.longitude,
        )
    else:
        logger.info("[LOC-TRACE][parsed-model] patient_location is None — frontend sent no location")

    try:
        return await run_emergency_pipeline(request)
    except OrchestrationError as exc:
        logger.warning("Emergency pipeline rejected request: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in emergency orchestrator")
        raise HTTPException(status_code=500, detail="Internal error processing emergency request") from exc
