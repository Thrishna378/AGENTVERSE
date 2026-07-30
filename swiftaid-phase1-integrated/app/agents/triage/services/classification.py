"""
Classifies a set of extracted symptoms into an EmergencyCategory, with a
confidence score.

Pure and deterministic — no I/O, no randomness — same design goal as
Agent 1's `scoring.py`: every category decision and confidence number is
traceable back to labeled weights in `_CATEGORY_SYMPTOM_WEIGHTS` below.
"""
from __future__ import annotations

from app.agents.triage.config import settings
from app.agents.triage.models import EmergencyCategory

# Per-category symptom weights. A symptom can contribute to more than one
# category (e.g. "breathing_difficulty" matters for both RESPIRATORY and
# ALLERGIC_REACTION) — the category with the highest *total* weight from the
# symptoms actually present wins.
_CATEGORY_SYMPTOM_WEIGHTS: dict[EmergencyCategory, dict[str, int]] = {
    EmergencyCategory.CARDIAC: {
        "chest_pain": 3, "radiating_pain": 3, "sweating": 2, "breathing_difficulty": 1,
    },
    EmergencyCategory.STROKE: {
        "stroke_symptoms": 4, "numbness": 2, "severe_headache": 1, "dizziness": 1,
    },
    EmergencyCategory.TRAUMA: {
        "accident_trauma": 4, "bleeding": 3, "fractures": 3,
    },
    EmergencyCategory.BURN: {
        "burns": 4,
    },
    EmergencyCategory.POISONING: {
        "poisoning_ingestion": 4, "vomiting": 1,
    },
    EmergencyCategory.RESPIRATORY: {
        "breathing_difficulty": 4,
    },
    EmergencyCategory.NEUROLOGICAL: {
        "seizures": 4, "numbness": 1, "severe_headache": 1,
    },
    EmergencyCategory.ALLERGIC_REACTION: {
        "allergic_reaction": 4, "breathing_difficulty": 1,
    },
    EmergencyCategory.OBSTETRIC: {
        "labor_signs": 4,
    },
    # PEDIATRIC and GENERAL_ER are handled by dedicated rules below rather
    # than a symptom-weight table: PEDIATRIC is about *who* the patient is,
    # not a symptom cluster, and GENERAL_ER is the fallback when nothing
    # else scores above zero.
}


def classify(symptoms: list[str], pediatric_context: bool) -> tuple[EmergencyCategory, float, int]:
    """
    Return (category, confidence, matched_weight_count).

    `matched_weight_count` is the number of symptoms that contributed to
    the winning category's score — exposed so urgency scoring and reasoning
    generation don't have to recompute it.
    """
    scores: dict[EmergencyCategory, int] = {}
    matched_counts: dict[EmergencyCategory, int] = {}

    for category, weights in _CATEGORY_SYMPTOM_WEIGHTS.items():
        matched = [s for s in symptoms if s in weights]
        if matched:
            scores[category] = sum(weights[s] for s in matched)
            matched_counts[category] = len(matched)

    if not scores:
        if pediatric_context:
            return EmergencyCategory.PEDIATRIC, settings.confidence_floor, 0
        return EmergencyCategory.GENERAL_ER, settings.confidence_floor, 0

    best_category = max(scores, key=scores.get)

    # A pediatric patient with a recognized symptom cluster still routes to
    # the clinically relevant category (e.g. a child with breathing
    # difficulty is RESPIRATORY, not a bare PEDIATRIC label) — the pediatric
    # context is preserved separately via `pediatric_context` for the
    # hospital-intelligence mapping and first-aid guidance, not overwritten
    # here. This keeps the category "what's wrong" and context "who it is".

    matched_count = matched_counts[best_category]
    confidence = min(
        settings.confidence_ceiling,
        settings.confidence_floor + matched_count * settings.confidence_step_per_extra_symptom,
    )
    return best_category, round(confidence, 2), matched_count
