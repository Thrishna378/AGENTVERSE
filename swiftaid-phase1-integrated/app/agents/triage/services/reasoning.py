"""
Builds a plain-English reasoning string from the triage decision, so a
patient/relative (or a downstream agent's UI) can see *why* the chatbot
concluded what it did — the same "explainable AI" goal as Agent 1's
`scoring._build_reasoning`.
"""
from __future__ import annotations

from app.agents.triage.models import EmergencyCategory, UrgencyLevel

_CATEGORY_LABELS: dict[EmergencyCategory, str] = {
    EmergencyCategory.CARDIAC: "a possible cardiac emergency",
    EmergencyCategory.STROKE: "possible stroke symptoms",
    EmergencyCategory.TRAUMA: "a traumatic injury",
    EmergencyCategory.BURN: "a burn injury",
    EmergencyCategory.POISONING: "possible poisoning or overdose",
    EmergencyCategory.RESPIRATORY: "a respiratory emergency",
    EmergencyCategory.PEDIATRIC: "a pediatric emergency",
    EmergencyCategory.OBSTETRIC: "an obstetric emergency",
    EmergencyCategory.NEUROLOGICAL: "a possible neurological emergency",
    EmergencyCategory.ALLERGIC_REACTION: "a possible severe allergic reaction",
    EmergencyCategory.GENERAL_ER: "a general emergency needing assessment",
}


def build_reasoning(
    symptoms: list[str],
    category: EmergencyCategory,
    urgency: UrgencyLevel,
    confidence: float,
    pediatric_context: bool,
) -> str:
    if not symptoms:
        base = (
            "No specific symptoms could be confidently extracted from the message, "
            "so this is treated as a general emergency needing in-person assessment."
        )
    else:
        readable_symptoms = ", ".join(s.replace("_", " ") for s in symptoms)
        base = (
            f"Reported symptoms ({readable_symptoms}) are consistent with "
            f"{_CATEGORY_LABELS.get(category, 'an emergency needing assessment')}."
        )

    urgency_note = {
        UrgencyLevel.CRITICAL: "This combination is treated as life-threatening and time-critical.",
        UrgencyLevel.HIGH: "This is treated as urgent and needs prompt medical care.",
        UrgencyLevel.MODERATE: "This warrants medical attention soon, though it does not appear immediately life-threatening.",
        UrgencyLevel.LOW: "This does not appear immediately life-threatening based on the information given.",
    }[urgency]

    pediatric_note = " The patient appears to be a child; pediatric-specific caution is advised." if pediatric_context else ""

    confidence_note = f"Confidence in this assessment is {round(confidence * 100)}%, based on the number and specificity of matched symptoms."

    return f"{base} {urgency_note}{pediatric_note} {confidence_note}"
