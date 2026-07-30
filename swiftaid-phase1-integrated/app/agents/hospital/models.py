"""
Data contracts for the Hospital Intelligence Agent.

These models are the "interface" other agents (Traffic, Communication, GPS)
will eventually consume, so field names are kept stable and self-descriptive
rather than terse.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class EmergencyType(str, Enum):
    TRAUMA = "trauma"
    CARDIAC = "cardiac"
    STROKE = "stroke"
    RESPIRATORY = "respiratory"
    PEDIATRIC = "pediatric"
    OBSTETRIC = "obstetric"
    BURN = "burn"
    POISONING = "poisoning"
    GENERAL = "general"


class Severity(str, Enum):
    CRITICAL = "critical"      # life-threatening, needs ICU-capable facility
    SERIOUS = "serious"        # urgent, stable enough for standard ER
    MODERATE = "moderate"


class PatientLocation(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class HospitalIntelligenceRequest(BaseModel):
    """What Agent 5 (Emergency Assistant Chatbot) hands off to this agent."""
    location: PatientLocation
    emergency_type: EmergencyType
    severity: Severity = Severity.SERIOUS
    patient_count: int = Field(default=1, ge=1, le=50)
    requires_icu: Optional[bool] = None  # if None, inferred from severity

    @field_validator("requires_icu")
    @classmethod
    def infer_icu_later(cls, v):
        return v  # inference happens in the service layer, not validation


class HospitalCandidate(BaseModel):
    """A single hospital after data collection + simulation, pre-scoring."""
    osm_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float
    address: Optional[str] = None
    data_source: str  # "osm" (live) or "verified_database" (curated real-hospital fallback)

    # Simulated / real-time operational state
    emergency_beds_available: int
    icu_beds_available: int
    estimated_wait_minutes: int
    has_specialist_match: bool
    specialties: list[str]


class ScoredHospital(BaseModel):
    """A hospital candidate after scoring, ready for the dashboard."""
    osm_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float
    address: Optional[str] = None
    data_source: str

    emergency_beds_available: int
    icu_beds_available: int
    estimated_wait_minutes: int
    specialties: list[str]

    recommendation_score: float = Field(..., ge=0, le=100)
    confidence_percent: float = Field(..., ge=0, le=100)
    reasoning: str
    factor_breakdown: dict[str, float]  # per-factor contribution, for the UI

    # Real driving ETA (OpenRouteService), replacing a straight-line
    # estimate for the hospitals actually shown to the user. `distance_km`
    # above is left as the haversine value used for ranking every
    # candidate; `travel_time_minutes`/`distance_source` describe the
    # routed result computed only for the hospitals returned to the
    # caller. See services/routing.py.
    travel_time_minutes: Optional[int] = None
    distance_source: str = "haversine"


class HospitalIntelligenceResponse(BaseModel):
    request_id: str
    ranked_hospitals: list[ScoredHospital]
    top_recommendation_id: Optional[str] = None
    data_source_summary: str  # e.g. "3 live, 2 simulated"
    generated_at: str
