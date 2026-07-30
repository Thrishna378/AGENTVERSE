"""
Turns a HospitalCandidate into a ScoredHospital: a 0-100 recommendation
score, a confidence percentage, a per-factor breakdown (for a UI chart),
and a plain-English explanation.

Keeping this pure (no I/O, no randomness) makes it trivially unit-testable
and is what "explainable AI" actually means in practice here: every number
the dashboard shows can be traced back to a labeled factor in this file.
"""
from __future__ import annotations

from app.agents.hospital.config import settings
from app.agents.hospital.models import HospitalCandidate, ScoredHospital


def _normalize_distance(distance_km: float, max_relevant_km: float = 15.0) -> float:
    """Closer is better. 0km -> 1.0, max_relevant_km+ -> 0.0."""
    return max(0.0, 1.0 - min(distance_km, max_relevant_km) / max_relevant_km)


def _normalize_beds(beds: int, saturation_point: int = 6) -> float:
    """More beds is better, with diminishing returns past saturation_point."""
    return min(1.0, beds / saturation_point)


def _normalize_wait(wait_minutes: int, max_relevant_minutes: int = 90) -> float:
    """Shorter wait is better."""
    return max(0.0, 1.0 - min(wait_minutes, max_relevant_minutes) / max_relevant_minutes)


def score_candidate(candidate: HospitalCandidate) -> ScoredHospital:
    distance_factor = _normalize_distance(candidate.distance_km)
    bed_factor = _normalize_beds(candidate.emergency_beds_available)
    icu_factor = _normalize_beds(candidate.icu_beds_available, saturation_point=3)
    wait_factor = _normalize_wait(candidate.estimated_wait_minutes)
    specialist_factor = 1.0 if candidate.has_specialist_match else 0.3

    weighted = {
        "distance": distance_factor * settings.weight_distance,
        "bed_availability": bed_factor * settings.weight_bed_availability,
        "icu_availability": icu_factor * settings.weight_icu_availability,
        "wait_time": wait_factor * settings.weight_wait_time,
        "specialist_match": specialist_factor * settings.weight_specialist_match,
    }
    score_0_1 = sum(weighted.values())
    score_100 = round(score_0_1 * 100, 1)

    # Confidence reflects how much the underlying data is "real" vs simulated,
    # plus whether any hard blockers exist (e.g. zero beds -> low confidence
    # in recommending this hospital at all, even if distance is great).
    confidence = 90.0 if candidate.data_source == "osm" else 65.0
    if candidate.emergency_beds_available == 0:
        confidence -= 30
    if not candidate.has_specialist_match:
        confidence -= 10
    confidence = max(5.0, min(99.0, confidence))

    reasoning = _build_reasoning(candidate, weighted, score_100)

    return ScoredHospital(
        osm_id=candidate.osm_id,
        name=candidate.name,
        latitude=candidate.latitude,
        longitude=candidate.longitude,
        distance_km=candidate.distance_km,
        address=candidate.address,
        data_source=candidate.data_source,
        emergency_beds_available=candidate.emergency_beds_available,
        icu_beds_available=candidate.icu_beds_available,
        estimated_wait_minutes=candidate.estimated_wait_minutes,
        specialties=candidate.specialties,
        recommendation_score=score_100,
        confidence_percent=round(confidence, 1),
        reasoning=reasoning,
        factor_breakdown={k: round(v * 100, 1) for k, v in weighted.items()},
    )


def _build_reasoning(candidate: HospitalCandidate, weighted: dict[str, float], score_100: float) -> str:
    parts: list[str] = []

    if candidate.emergency_beds_available == 0:
        parts.append("no emergency beds currently available")
    else:
        parts.append(f"{candidate.emergency_beds_available} emergency bed(s) available")

    if candidate.icu_beds_available > 0:
        parts.append(f"{candidate.icu_beds_available} ICU bed(s) open")
    else:
        parts.append("no ICU capacity")

    parts.append(f"{candidate.distance_km} km away")
    parts.append(f"~{candidate.estimated_wait_minutes} min estimated wait")

    if candidate.has_specialist_match:
        parts.append("has a specialist matched to this emergency type")
    else:
        parts.append("no specialist match for this emergency type — general ER only")

    source_note = (
        "live OSM location data" if candidate.data_source == "osm"
        else "the verified local hospital database — a real, named hospital, though bed/wait "
             "figures are simulated since no live OSM data was available for this location"
    )

    dominant_factor = max(weighted, key=weighted.get)
    dominant_label = {
        "distance": "proximity",
        "bed_availability": "bed availability",
        "icu_availability": "ICU capacity",
        "wait_time": "short wait time",
        "specialist_match": "specialist match",
    }[dominant_factor]

    return (
        f"Score {score_100}/100, driven primarily by {dominant_label}. "
        f"{'; '.join(parts)}. Based on {source_note}."
    )
