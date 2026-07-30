"""
Data contracts for the Ambulance Dispatch & Fleet Intelligence Agent.

As with Agent 1 and Agent 2, these models double as the "interface" the
rest of SwiftAid consumes, so field names are kept stable and
self-descriptive. `EmergencyType` and `Severity` intentionally reuse the
exact same member *values* as Agent 1's enums of the same name (this agent
sits directly downstream of Agent 1's hospital selection), while `Severity`
additionally accepts "low" for forward compatibility with callers that
aren't Agent 1 — see services/priority.py for how that's reconciled with
Agent 1's three-tier scale. This agent does NOT import from Agent 1 or
Agent 2's codebases; the shared vocabulary is a deliberate wire-contract
agreement, not a code dependency.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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
    CRITICAL = "critical"  # life-threatening, highest dispatch priority
    SERIOUS = "serious"    # urgent, not immediately life-threatening
    MODERATE = "moderate"  # stable, standard priority
    LOW = "low"            # non-urgent transport


class Priority(str, Enum):
    HIGHEST = "Highest"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class AmbulanceStatus(str, Enum):
    AVAILABLE = "Available"
    EN_ROUTE = "En Route"
    BUSY = "Busy"
    MAINTENANCE = "Maintenance"


class VehicleType(str, Enum):
    BASIC = "basic"        # BLS: basic life support
    ADVANCED = "advanced"  # ALS: advanced life support
    ICU = "icu"            # mobile ICU, critical-care transport


class DispatchStatus(str, Enum):
    DISPATCHED = "DISPATCHED"
    EN_ROUTE = "EN_ROUTE"
    ARRIVED = "ARRIVED"
    COMPLETED = "COMPLETED"


class HospitalRef(BaseModel):
    """The hospital Agent 1 already selected. This agent does not re-score
    hospitals — it only needs the destination for ETA/reasoning context."""
    hospital_id: str
    name: str
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class PatientLocation(BaseModel):
    """Same shape as Agent 1's and Agent 2's PatientLocation, kept
    independent on purpose — this agent must not import from either
    codebase."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class DispatchRequest(BaseModel):
    """What an orchestrator hands off to this agent once Agent 1 has
    already picked a hospital."""
    hospital: HospitalRef
    patient: PatientLocation
    emergency_type: EmergencyType
    severity: Severity = Severity.SERIOUS


class Ambulance(BaseModel):
    """A single unit in the simulated fleet."""
    ambulance_id: str
    driver_name: str
    latitude: float
    longitude: float
    status: AmbulanceStatus
    fuel_level: int = Field(..., ge=0, le=100)
    vehicle_type: VehicleType
    equipment: list[str]
    current_assignment: Optional[str] = None  # dispatch_id, if any


class DispatchResponse(BaseModel):
    """Result of a successful dispatch request."""
    dispatch_id: str
    ambulance_id: str
    driver_name: str
    vehicle_type: VehicleType
    equipment: list[str]
    distance_km: float
    eta_minutes: int
    priority: Priority
    status: DispatchStatus
    selected_hospital: str
    reasoning: str
    generated_at: str
    # Ambulance's current position, so the frontend map can plot it and
    # draw the ambulance -> patient route (previously only the patient and
    # hospital were shown). `distance_source` records whether distance_km/
    # eta_minutes above came from a real route (OpenRouteService) or the
    # haversine + fixed-speed fallback. See services/routing.py.
    ambulance_latitude: float
    ambulance_longitude: float
    distance_source: str = "haversine"


class DispatchStatusResponse(BaseModel):
    """Result of looking up a previously created dispatch."""
    dispatch_id: str
    ambulance_id: str
    driver_name: str
    status: DispatchStatus
    priority: Priority
    eta_minutes: int
    selected_hospital: str
    reasoning: str
    created_at: str


class FleetStatusResponse(BaseModel):
    """Full fleet snapshot, for dashboards / debugging."""
    ambulances: list[Ambulance]
    total_ambulances: int
    available_count: int
    generated_at: str
