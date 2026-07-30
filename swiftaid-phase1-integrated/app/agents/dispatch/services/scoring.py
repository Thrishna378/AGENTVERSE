"""
Turns a candidate ambulance (plus its computed distance/ETA) into a
weighted selection score and a plain-English explanation.

Kept pure (no I/O, no randomness) for the same reason Agent 1's
scoring.py is pure: "explainable AI" here means every number can be traced
back to a labeled factor in this file, and the function is trivially
unit-testable in isolation from the fleet store or the API layer.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.dispatch.config import settings
from app.agents.dispatch.models import Ambulance, EmergencyType, Severity, VehicleType

# Equipment required for each emergency type, beyond the baseline every
# ambulance carries. Mirrors Agent 1's specialty-to-emergency-type mapping
# in services/simulation.py — same idea, applied to hardware instead of
# hospital departments.
_REQUIRED_EQUIPMENT: dict[EmergencyType, list[str]] = {
    EmergencyType.TRAUMA: ["trauma_kit"],
    EmergencyType.CARDIAC: ["cardiac_monitor", "defibrillator"],
    EmergencyType.STROKE: ["oxygen"],
    EmergencyType.RESPIRATORY: ["oxygen"],
    EmergencyType.PEDIATRIC: ["pediatric_kit"],
    EmergencyType.OBSTETRIC: ["obstetric_kit"],
    EmergencyType.BURN: ["burn_kit"],
    EmergencyType.POISONING: ["toxicology_kit"],
    EmergencyType.GENERAL: [],
}


@dataclass
class AmbulanceScore:
    ambulance: Ambulance
    distance_km: float
    eta_minutes: int
    total_score: float
    reasoning: str


def _required_equipment(emergency_type: EmergencyType, requires_als: bool) -> list[str]:
    required = list(_REQUIRED_EQUIPMENT.get(emergency_type, []))
    if requires_als:
        required.append("advanced_life_support")
    return required


def _equipment_match_factor(ambulance: Ambulance, required: list[str]) -> tuple[float, list[str]]:
    """1.0 if every required item is carried (or nothing is required);
    otherwise the fraction present, so a partial match still beats a
    complete mismatch rather than being scored identically to one."""
    if not required:
        return 1.0, []
    carried = set(ambulance.equipment)
    missing = [item for item in required if item not in carried]
    matched = len(required) - len(missing)
    return matched / len(required), missing


def _normalize_eta(eta_minutes: int) -> float:
    """Shorter ETA is better. 0 min -> 1.0, ceiling+ -> 0.0."""
    ceiling = settings.max_relevant_eta_minutes
    return max(0.0, 1.0 - min(eta_minutes, ceiling) / ceiling)


def _normalize_fuel(fuel_level: int) -> float:
    """More fuel is better; a near-empty tank is a real dispatch risk."""
    return fuel_level / 100.0


def score_ambulance(
    ambulance: Ambulance,
    distance_km: float,
    eta_minutes: int,
    emergency_type: EmergencyType,
    severity: Severity,
) -> AmbulanceScore:
    requires_als = severity == Severity.CRITICAL
    required_equipment = _required_equipment(emergency_type, requires_als)
    equipment_factor, missing_equipment = _equipment_match_factor(ambulance, required_equipment)

    eta_factor = _normalize_eta(eta_minutes)
    fuel_factor = _normalize_fuel(ambulance.fuel_level)

    weighted = {
        "eta": eta_factor * settings.weight_eta,
        "equipment_match": equipment_factor * settings.weight_equipment_match,
        "fuel_level": fuel_factor * settings.weight_fuel_level,
    }
    total_score = round(sum(weighted.values()) * 100, 2)

    reasoning = _build_reasoning(
        ambulance, distance_km, eta_minutes, equipment_factor, missing_equipment, weighted, total_score
    )

    return AmbulanceScore(
        ambulance=ambulance,
        distance_km=distance_km,
        eta_minutes=eta_minutes,
        total_score=total_score,
        reasoning=reasoning,
    )


def _build_reasoning(
    ambulance: Ambulance,
    distance_km: float,
    eta_minutes: int,
    equipment_factor: float,
    missing_equipment: list[str],
    weighted: dict[str, float],
    total_score: float,
) -> str:
    parts: list[str] = [f"{distance_km} km away", f"ETA {eta_minutes} min"]

    if equipment_factor >= 1.0:
        parts.append("fully equipped for this emergency type")
    elif equipment_factor > 0:
        parts.append(f"partially equipped (missing {', '.join(missing_equipment)})")
    else:
        parts.append(f"not equipped for this emergency type (missing {', '.join(missing_equipment)})")

    parts.append(f"{ambulance.fuel_level}% fuel")

    dominant_factor = max(weighted, key=weighted.get)
    dominant_label = {
        "eta": "shortest ETA",
        "equipment_match": "equipment match",
        "fuel_level": "fuel level",
    }[dominant_factor]

    return (
        f"Score {total_score}/100, driven primarily by {dominant_label}. "
        f"{'; '.join(parts)}."
    )
