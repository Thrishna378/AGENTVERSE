"""
Centralized configuration for the AI Emergency Triage Chatbot Agent.

Kept as a single Settings object (rather than scattered constants) so that
every tunable — confidence floors/ceilings, urgency thresholds, intensity
modifiers — has one obvious home, mirroring Agent 1's config pattern so a
developer who knows one agent immediately knows where to look in the other.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Service identity ---
    service_name: str = "swiftaid-triage-chatbot"
    api_prefix: str = "/api/v1/triage"

    # --- Confidence shaping ---
    # Confidence starts at this floor when nothing recognizable is found,
    # and climbs toward the ceiling as more corroborating symptoms line up
    # with the winning category (see services/classification.py).
    confidence_floor: float = 0.30
    confidence_ceiling: float = 0.97
    confidence_step_per_extra_symptom: float = 0.12

    # --- Urgency thresholds (0-10 raw symptom-severity score -> bucket) ---
    # See services/urgency.py for how the raw score is derived.
    urgency_critical_threshold: int = 9
    urgency_high_threshold: int = 6
    urgency_moderate_threshold: int = 3

    # --- Intensity modifiers ---
    # Words that bump the raw urgency score up by one point when present,
    # e.g. "severe chest pain" is treated as more urgent than "chest pain".
    intensity_bump: int = 1
    max_raw_urgency_score: int = 10

    class Config:
        env_prefix = "SWIFTAID_TRIAGE_"


settings = Settings()
