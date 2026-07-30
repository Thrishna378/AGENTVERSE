"""
Data contracts for the AI Emergency Triage Chatbot Agent.

As with Agent 1, these models double as the "interface" other agents will
eventually consume — in particular, `HospitalIntelligencePayload` is shaped
so it can be handed to Agent 1's `HospitalIntelligenceRequest` almost as-is.
This agent never calls Agent 1 directly (see services/triage_engine.py); it
only produces a typed, ready-to-forward payload and leaves the actual call
to whatever orchestrates the two agents.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class EmergencyCategory(str, Enum):
    """Broad emergency categories this chatbot can recognize.

    This is intentionally a superset of Agent 1's `EmergencyType` — this
    agent talks to patients in natural language, which surfaces categories
    (e.g. NEUROLOGICAL, ALLERGIC_REACTION) that are useful conversationally
    but that Agent 1's hospital-scoring model doesn't need to distinguish.
    See services/hospital_mapping.py for how these collapse down to Agent 1's
    narrower vocabulary.
    """
    CARDIAC = "cardiac"
    STROKE = "stroke"
    TRAUMA = "trauma"
    BURN = "burn"
    POISONING = "poisoning"
    RESPIRATORY = "respiratory"
    PEDIATRIC = "pediatric"
    OBSTETRIC = "obstetric"
    NEUROLOGICAL = "neurological"
    ALLERGIC_REACTION = "allergic_reaction"
    GENERAL_ER = "general_er"


class UrgencyLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class PatientLocation(BaseModel):
    """Same shape as Agent 1's PatientLocation, kept independent on purpose —
    this agent must not import from Agent 1's codebase."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class TriageAnalyzeRequest(BaseModel):
    """A single free-text emergency description, optionally with location."""
    message: str = Field(..., min_length=1, max_length=2000)
    patient_location: Optional[PatientLocation] = None

    @field_validator("message")
    @classmethod
    def message_must_have_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must contain non-whitespace text")
        return v


class TriageChatRequest(BaseModel):
    """Conversational entry point. `conversation_id` is accepted so a future
    multi-turn frontend can thread messages, but this agent treats every
    message as a fresh, self-contained analysis — no server-side session
    state is kept (mirrors Agent 1's stateless-by-design choice)."""
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    patient_location: Optional[PatientLocation] = None

    @field_validator("message")
    @classmethod
    def message_must_have_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must contain non-whitespace text")
        return v


class HospitalIntelligencePayload(BaseModel):
    """Ready-to-forward request body for Agent 1's `/query` endpoint.

    Field names deliberately match `HospitalIntelligenceRequest` in Agent 1
    (`emergency_type`, `severity`, `location`) so the orchestrator layer can
    forward this object with zero renaming. This agent constructs it but
    never sends it anywhere itself.
    """
    location: Optional[PatientLocation] = None
    emergency_type: str  # one of Agent 1's EmergencyType values
    severity: str  # one of Agent 1's Severity values
    requires_icu: Optional[bool] = None


class TriageAnalysis(BaseModel):
    """The full structured triage result."""
    emergency_type: EmergencyCategory
    urgency: UrgencyLevel
    confidence: float = Field(..., ge=0, le=1)
    symptoms: list[str]
    reasoning: str
    first_aid: list[str]
    recommended_action: str
    disclaimer: str
    hospital_intelligence_payload: HospitalIntelligencePayload


class TriageAnalyzeResponse(BaseModel):
    request_id: str
    analysis: TriageAnalysis
    generated_at: str


class TriageChatResponse(BaseModel):
    """Same analysis as /analyze, plus a human-readable reply formatted for
    a chat UI (matching the conversational example in the spec)."""
    request_id: str
    conversation_id: Optional[str] = None
    reply: str
    analysis: TriageAnalysis
    generated_at: str
