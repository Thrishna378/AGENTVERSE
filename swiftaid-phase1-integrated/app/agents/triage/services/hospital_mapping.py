"""
Maps this agent's EmergencyCategory/UrgencyLevel vocabulary onto Agent 1's
EmergencyType/Severity vocabulary, producing a `HospitalIntelligencePayload`
that an orchestrator can forward to Agent 1's `/query` endpoint essentially
unchanged.

This module intentionally does NOT import anything from Agent 1's codebase
and does NOT make any network call to it — per the spec, this agent only
exposes clean, integration-ready data. Field values are plain strings
matching Agent 1's enum *values* (not Agent 1's enum classes), so the two
services stay decoupled at the source-code level while agreeing on a wire
contract.
"""
from __future__ import annotations

from app.agents.triage.models import EmergencyCategory, HospitalIntelligencePayload, PatientLocation, UrgencyLevel

# EmergencyCategory -> Agent 1 EmergencyType value. Categories Agent 1 has
# no equivalent for collapse to "general" — Agent 1's own general-ER
# specialty already matches every emergency type, so nothing is lost by
# falling back rather than guessing.
_CATEGORY_TO_AGENT1_TYPE: dict[EmergencyCategory, str] = {
    EmergencyCategory.CARDIAC: "cardiac",
    EmergencyCategory.STROKE: "stroke",
    EmergencyCategory.TRAUMA: "trauma",
    EmergencyCategory.BURN: "burn",
    EmergencyCategory.POISONING: "poisoning",
    EmergencyCategory.RESPIRATORY: "respiratory",
    EmergencyCategory.PEDIATRIC: "pediatric",
    EmergencyCategory.OBSTETRIC: "obstetric",
    EmergencyCategory.NEUROLOGICAL: "general",
    EmergencyCategory.ALLERGIC_REACTION: "general",
    EmergencyCategory.GENERAL_ER: "general",
}

# UrgencyLevel -> Agent 1 Severity value. Agent 1 has no "low"/"high"
# tiers, only critical/serious/moderate, so HIGH folds into "serious" and
# LOW folds into "moderate" (Agent 1's least-severe tier).
_URGENCY_TO_AGENT1_SEVERITY: dict[UrgencyLevel, str] = {
    UrgencyLevel.CRITICAL: "critical",
    UrgencyLevel.HIGH: "serious",
    UrgencyLevel.MODERATE: "serious",
    UrgencyLevel.LOW: "moderate",
}


def build_hospital_intelligence_payload(
    category: EmergencyCategory,
    urgency: UrgencyLevel,
    patient_location: PatientLocation | None,
) -> HospitalIntelligencePayload:
    """Build the payload another service could forward to Agent 1's
    `/api/v1/hospital-intelligence/query` endpoint. `requires_icu` is left
    unset (None) so Agent 1 infers it from severity, exactly as Agent 1's
    own `_infer_requires_icu` already supports."""
    return HospitalIntelligencePayload(
        location=patient_location,
        emergency_type=_CATEGORY_TO_AGENT1_TYPE.get(category, "general"),
        severity=_URGENCY_TO_AGENT1_SEVERITY.get(urgency, "moderate"),
        requires_icu=None,
    )
