"""
Predicts urgency (LOW / MODERATE / HIGH / CRITICAL) from extracted symptoms.

Design: each symptom has a fixed base severity score on a 0-10 scale; the
raw urgency score is the *maximum* base severity among symptoms present
(the most dangerous symptom drives urgency, rather than an average that
could dilute a single critical sign), optionally bumped by one point when
an intensity word ("severe", "sudden", ...) is present. The raw score is
then bucketed using the thresholds in `app.config.settings`.

Certain categories (cardiac, stroke) are inherently time-critical even from
a single matched symptom, so they carry a per-category urgency floor that
the raw-score bucket cannot fall below.
"""
from __future__ import annotations

from app.agents.triage.config import settings
from app.agents.triage.models import EmergencyCategory, UrgencyLevel

# Base severity, 0 (trivial) to 10 (immediately life-threatening).
_SYMPTOM_BASE_SEVERITY: dict[str, int] = {
    "unconsciousness": 10,
    "breathing_difficulty": 9,
    "stroke_symptoms": 9,
    "seizures": 8,
    "poisoning_ingestion": 7,
    "chest_pain": 7,
    "allergic_reaction": 6,
    "radiating_pain": 6,
    "bleeding": 6,
    "labor_signs": 6,
    "accident_trauma": 6,
    "burns": 5,
    "fractures": 5,
    "numbness": 4,
    "severe_headache": 4,
    "high_fever": 4,
    "sweating": 3,
    "fever": 3,
    "vomiting": 3,
    "dizziness": 3,
    "abdominal_pain": 3,
}

# Categories that are time-critical enough to never be scored below HIGH,
# even if only a single, otherwise-moderate symptom triggered them.
_CATEGORY_URGENCY_FLOOR: dict[EmergencyCategory, UrgencyLevel] = {
    EmergencyCategory.CARDIAC: UrgencyLevel.HIGH,
    EmergencyCategory.STROKE: UrgencyLevel.HIGH,
}

_LEVEL_ORDER = [UrgencyLevel.LOW, UrgencyLevel.MODERATE, UrgencyLevel.HIGH, UrgencyLevel.CRITICAL]


def _bucket_for_score(score: int) -> UrgencyLevel:
    if score >= settings.urgency_critical_threshold:
        return UrgencyLevel.CRITICAL
    if score >= settings.urgency_high_threshold:
        return UrgencyLevel.HIGH
    if score >= settings.urgency_moderate_threshold:
        return UrgencyLevel.MODERATE
    return UrgencyLevel.LOW


def _apply_floor(level: UrgencyLevel, floor: UrgencyLevel | None) -> UrgencyLevel:
    if floor is None:
        return level
    return floor if _LEVEL_ORDER.index(floor) > _LEVEL_ORDER.index(level) else level


def predict_urgency(
    symptoms: list[str],
    category: EmergencyCategory,
    intensity_bump: int,
) -> tuple[UrgencyLevel, int]:
    """Return (urgency_level, raw_score) for reasoning/explainability."""
    if not symptoms:
        # No recognizable symptoms: neither dismiss the patient nor assume
        # the worst — MODERATE prompts a professional assessment without
        # crying wolf on every unparsed message.
        return UrgencyLevel.MODERATE, 0

    raw_score = max(_SYMPTOM_BASE_SEVERITY.get(s, 0) for s in symptoms)
    raw_score = min(settings.max_raw_urgency_score, raw_score + intensity_bump * settings.intensity_bump)

    level = _bucket_for_score(raw_score)
    level = _apply_floor(level, _CATEGORY_URGENCY_FLOOR.get(category))
    return level, raw_score
