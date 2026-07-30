"""
Orchestrates Agent 2 (Triage Chatbot): extract symptoms -> classify
emergency category -> predict urgency -> assemble first-aid guidance and
reasoning -> map to an Agent-1-ready payload -> return the full structured
response.

Mirrors the shape of Agent 1's `hospital_intelligence.run_hospital_intelligence`:
a single async orchestration function, request_id/generated_at stamped at
the top level, everything underneath it a pure function.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from app.agents.triage.models import (
    PatientLocation,
    TriageAnalysis,
    TriageAnalyzeRequest,
    TriageAnalyzeResponse,
    TriageChatRequest,
    TriageChatResponse,
)
from app.agents.triage.services import first_aid, reasoning
from app.agents.triage.services.classification import classify
from app.agents.triage.services.hospital_mapping import build_hospital_intelligence_payload
from app.agents.triage.services.symptom_extraction import detect_intensity_bump, detect_pediatric_context, extract_symptoms
from app.agents.triage.services.urgency import predict_urgency

logger = logging.getLogger(__name__)

_DISCLAIMER = (
    "This is an automated, rule-based assessment for informational purposes only. "
    "It is not a medical diagnosis and does not replace professional medical judgment. "
    "If this is a real emergency, call your local emergency services immediately."
)


class TriageProcessingError(Exception):
    """Raised when a triage request cannot be processed at all (e.g. no
    usable text). Analogous to Agent 1's `OSMUnavailableError` — a named
    exception the API layer can catch and translate into a clean HTTP
    response, rather than a bare exception leaking through."""


def _run_analysis(message: str, patient_location: PatientLocation | None) -> TriageAnalysis:
    if not message or not message.strip():
        raise TriageProcessingError("message must contain non-whitespace text")

    symptoms = extract_symptoms(message)
    pediatric_context = detect_pediatric_context(message)
    intensity_bump = detect_intensity_bump(message)

    category, confidence, _matched_count = classify(symptoms, pediatric_context)
    urgency, _raw_score = predict_urgency(symptoms, category, intensity_bump)

    tips = first_aid.build_first_aid(category, urgency, symptoms)
    action = first_aid.recommended_action(urgency)
    reasoning_text = reasoning.build_reasoning(symptoms, category, urgency, confidence, pediatric_context)
    hospital_payload = build_hospital_intelligence_payload(category, urgency, patient_location)

    return TriageAnalysis(
        emergency_type=category,
        urgency=urgency,
        confidence=confidence,
        symptoms=symptoms,
        reasoning=reasoning_text,
        first_aid=tips,
        recommended_action=action,
        disclaimer=_DISCLAIMER,
        hospital_intelligence_payload=hospital_payload,
    )


async def run_analyze(request: TriageAnalyzeRequest) -> TriageAnalyzeResponse:
    analysis = _run_analysis(request.message, request.patient_location)
    return TriageAnalyzeResponse(
        request_id=str(uuid.uuid4()),
        analysis=analysis,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


def _format_chat_reply(analysis: TriageAnalysis) -> str:
    """Render the analysis in the conversational shape shown in the spec:
    a short human-readable summary a patient or relative can read at a
    glance, before the structured JSON."""
    symptoms_line = ", ".join(s.replace("_", " ") for s in analysis.symptoms) or "none confidently identified"
    first_aid_lines = "\n".join(f"- {tip}" for tip in analysis.first_aid)

    return (
        f"Possible emergency: {analysis.emergency_type.value.replace('_', ' ').title()}\n\n"
        f"Urgency: {analysis.urgency.value.title()}\n\n"
        f"Symptoms noted: {symptoms_line}\n\n"
        f"Reasoning: {analysis.reasoning}\n\n"
        f"Recommended action: {analysis.recommended_action}\n\n"
        f"First aid:\n{first_aid_lines}\n\n"
        f"{analysis.disclaimer}"
    )


async def run_chat(request: TriageChatRequest) -> TriageChatResponse:
    analysis = _run_analysis(request.message, request.patient_location)
    return TriageChatResponse(
        request_id=str(uuid.uuid4()),
        conversation_id=request.conversation_id,
        reply=_format_chat_reply(analysis),
        analysis=analysis,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
