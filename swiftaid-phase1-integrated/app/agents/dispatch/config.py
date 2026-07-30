"""
Centralized configuration for the Ambulance Dispatch & Fleet Intelligence
Agent.

Kept as a single Settings object (rather than scattered constants) so that
every tunable — traffic speed, turnout delay, scoring weights, ETA
normalization — has one obvious home. Mirrors Agent 1's and Agent 2's
config pattern so a developer who knows one agent immediately knows where
to look in the other.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Service identity ---
    service_name: str = "swiftaid-ambulance-dispatch"
    dispatch_prefix: str = "/api/v1/dispatch"
    fleet_prefix: str = "/api/v1/fleet"

    # --- ETA estimation ---
    # Average effective road speed used for the demo's deterministic ETA
    # model. A single citywide average is a deliberate simplification —
    # see README "Known simplifications" for what a real routing-based
    # Traffic Intelligence agent would add on top of this.
    average_traffic_speed_kmph: float = 40.0
    dispatch_turnout_minutes: float = 1.5  # crew mobilization time before wheels roll
    max_relevant_eta_minutes: float = 30.0  # ETA normalization ceiling for scoring

    # --- Ambulance selection scoring weights (must sum to 1.0; validated at startup) ---
    weight_eta: float = 0.55
    weight_equipment_match: float = 0.30
    weight_fuel_level: float = 0.15

    # --- Fuel ---
    low_fuel_threshold_percent: int = 20  # informational only; not a hard filter

    # --- OpenRouteService (real driving distance/ETA for the ambulance
    # actually dispatched, replacing the straight-line + fixed-speed
    # estimate used for ranking every candidate). Requires a free API key
    # from https://openrouteservice.org/ — if unset, or a request fails,
    # falls back to the existing haversine + average-speed model. See
    # services/routing.py.
    ors_api_key: str = ""
    ors_base_url: str = "https://api.openrouteservice.org/v2/directions/driving-car"
    ors_request_timeout_seconds: float = 4.0

    class Config:
        env_prefix = "SWIFTAID_DISPATCH_"


settings = Settings()

_weight_sum = settings.weight_eta + settings.weight_equipment_match + settings.weight_fuel_level
assert abs(_weight_sum - 1.0) < 1e-6, f"Scoring weights must sum to 1.0, got {_weight_sum}"
