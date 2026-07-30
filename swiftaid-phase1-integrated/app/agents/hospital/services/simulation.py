"""
Simulates hospital operational state: bed counts, ICU capacity, wait times,
and specialist coverage.

Two situations need this module:
  1. Overpass is unreachable -> we simulate entire hospitals (fallback mode).
  2. Overpass IS reachable -> real hospitals exist, but OSM has no live feed
     of bed occupancy, so we still simulate *operational* state on top of
     real *location* data. This mirrors the real-world constraint: no public
     API exposes live ER bed counts, so any hackathon-realistic system has
     to simulate this layer regardless of network access.

Simulation is seeded per-hospital-id so results are stable within a single
process run (a hospital doesn't flicker between calls a second apart),
while still varying across hospitals and across separate app restarts.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from app.agents.hospital.models import EmergencyType

# Which emergency types each simulated specialty can treat.
_SPECIALTY_TO_EMERGENCY_TYPES: dict[str, list[EmergencyType]] = {
    "trauma_center": [EmergencyType.TRAUMA, EmergencyType.BURN],
    "cardiac_unit": [EmergencyType.CARDIAC],
    "stroke_center": [EmergencyType.STROKE],
    "pulmonology": [EmergencyType.RESPIRATORY],
    "pediatrics": [EmergencyType.PEDIATRIC],
    "obstetrics": [EmergencyType.OBSTETRIC],
    "toxicology": [EmergencyType.POISONING],
    "general_er": list(EmergencyType),  # every general ER handles GENERAL
}

_ALL_SPECIALTIES = list(_SPECIALTY_TO_EMERGENCY_TYPES.keys())


@dataclass
class SimulatedState:
    emergency_beds_available: int
    icu_beds_available: int
    estimated_wait_minutes: int
    specialties: list[str]
    has_specialist_match: bool


def _rng_for(osm_id: str) -> random.Random:
    """Deterministic per-hospital RNG so state is stable within a process run."""
    return random.Random(osm_id)


def simulate_operational_state(
    osm_id: str,
    emergency_type: EmergencyType,
    tagged_specialties: list[str] | None = None,
) -> SimulatedState:
    rng = _rng_for(osm_id)

    # Every hospital has a general ER; larger hospitals get 1-3 extra specialties.
    specialties = {"general_er"}
    if tagged_specialties:
        # Map any real OSM-tagged specialties we recognize.
        specialties |= {
            s for s in tagged_specialties
            if s.replace(" ", "_").lower() in _ALL_SPECIALTIES
        }
    extra_count = rng.randint(0, 3)
    specialties |= set(rng.sample(_ALL_SPECIALTIES, k=extra_count))

    has_specialist_match = any(
        emergency_type in _SPECIALTY_TO_EMERGENCY_TYPES.get(s, [])
        for s in specialties
    )

    # Bed capacity: skewed so most hospitals have *some* capacity, but not all.
    emergency_beds_available = rng.choices(
        population=[0, 1, 2, 3, 4, 5, 6, 8, 10],
        weights=[5, 10, 15, 15, 15, 12, 10, 10, 8],
        k=1,
    )[0]
    icu_beds_available = rng.choices(
        population=[0, 1, 2, 3, 4],
        weights=[20, 25, 25, 20, 10],
        k=1,
    )[0]

    # Wait time correlates loosely with bed scarcity.
    base_wait = rng.randint(5, 45)
    scarcity_penalty = max(0, 4 - emergency_beds_available) * 6
    estimated_wait_minutes = min(120, base_wait + scarcity_penalty)

    return SimulatedState(
        emergency_beds_available=emergency_beds_available,
        icu_beds_available=icu_beds_available,
        estimated_wait_minutes=estimated_wait_minutes,
        specialties=sorted(specialties),
        has_specialist_match=has_specialist_match,
    )


    # NOTE: this module used to also expose `generate_fallback_hospital_name`,
    # a fixed list of fictional placeholder names ("Riverside Medical
    # Center" etc.) used when OSM was unreachable. That fallback path now
    # uses app.agents.hospital.services.verified_hospitals — a curated
    # database of real, named hospitals — instead, so the fictional name
    # generator has been removed entirely rather than left unused.
