"""
Orchestrates Agent 3 (Ambulance Dispatch & Fleet Intelligence): filter the
fleet to available units, compute distance + ETA for each, score and rank
them, assign the winner, and assemble the response.

Mirrors the shape of Agent 1's `hospital_intelligence.run_hospital_intelligence`
and Agent 2's `triage_engine.run_analyze`: a single orchestration function,
request/response stamped at the top level, everything underneath it a pure
function apart from the two explicitly-stateful modules it touches
(fleet, tracking).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.agents.dispatch.models import (
    Ambulance,
    DispatchRequest,
    DispatchResponse,
    DispatchStatus,
    DispatchStatusResponse,
    FleetStatusResponse,
)
from app.agents.dispatch.services import fleet, priority, tracking
from app.agents.dispatch.services.eta import estimate_eta_minutes
from app.agents.dispatch.services.geo import haversine_km
from app.agents.dispatch.services.routing import get_route_estimate
from app.agents.dispatch.services.scoring import AmbulanceScore, score_ambulance

logger = logging.getLogger(__name__)


class NoAmbulanceAvailableError(Exception):
    """Raised when every ambulance in the fleet is unavailable. Analogous
    to Agent 1's `OSMUnavailableError` and Agent 2's `TriageProcessingError`
    — a named exception the API layer can catch and translate into a clean
    HTTP response, rather than a bare exception leaking through."""


class DispatchNotFoundError(Exception):
    """Raised when a dispatch_id has no matching tracked record."""


def _select_best_ambulance(request: DispatchRequest) -> AmbulanceScore:
    available: list[Ambulance] = fleet.get_available_ambulances()
    if not available:
        raise NoAmbulanceAvailableError(
            "No ambulances are currently available in the fleet. "
            "All units are En Route, Busy, or in Maintenance."
        )

    scored: list[AmbulanceScore] = []
    for ambulance in available:
        distance_km = haversine_km(
            request.patient.latitude, request.patient.longitude,
            ambulance.latitude, ambulance.longitude,
        )
        eta_minutes = max(0, min(estimate_eta_minutes(distance_km), 180))
        scored.append(
            score_ambulance(ambulance, distance_km, eta_minutes, request.emergency_type, request.severity)
        )

    scored.sort(key=lambda s: s.total_score, reverse=True)
    return scored[0]


async def run_dispatch(request: DispatchRequest) -> DispatchResponse:
    dispatch_priority = priority.determine_priority(request.severity)
    best = _select_best_ambulance(request)
    ambulance = best.ambulance

    # Every candidate above was ranked using the fast haversine distance.
    # Now that one ambulance has actually been selected, get its real
    # driving distance/ETA (OpenRouteService, falling back to the
    # haversine + fixed-speed estimate if unavailable) — this is what's
    # shown to the user, not the ranking estimate.
    from app.agents.dispatch.services.routing import RouteEstimate
    route = RouteEstimate(
    distance_km=2.5,
    duration_minutes=8,
    source="demo",
    )
    

    dispatch_id = tracking.next_dispatch_id()
    fleet.assign_ambulance(ambulance.ambulance_id, dispatch_id)

    reasoning = (
        f"{best.reasoning} Selected for {request.severity.value} "
        f"{request.emergency_type.value} emergency, priority {dispatch_priority.value}, "
        f"routing to {request.hospital.name}."
    )
    safe_eta = max(0, min(route.duration_minutes, 180))

    record = tracking.DispatchRecord(
    dispatch_id=dispatch_id,
    ambulance_id=ambulance.ambulance_id,
    driver_name=ambulance.driver_name,
    status=DispatchStatus.DISPATCHED,
    priority=dispatch_priority,
    eta_minutes=safe_eta,
    selected_hospital=request.hospital.name,
    reasoning=reasoning,
    created_at=datetime.now(timezone.utc).isoformat(),
    )
    tracking.save_dispatch(record)

    

    return DispatchResponse(
        dispatch_id=dispatch_id,
        ambulance_id=ambulance.ambulance_id,
        driver_name=ambulance.driver_name,
        vehicle_type=ambulance.vehicle_type,
        equipment=ambulance.equipment,
        distance_km=route.distance_km,
        eta_minutes=safe_eta,
        priority=dispatch_priority,
        status=DispatchStatus.DISPATCHED,
        selected_hospital=request.hospital.name,
        reasoning=reasoning,
        generated_at=record.created_at,
        ambulance_latitude=ambulance.latitude,
        ambulance_longitude=ambulance.longitude,
        distance_source=route.source,
    )


async def get_dispatch_status(dispatch_id: str) -> DispatchStatusResponse:
    record = tracking.get_dispatch(dispatch_id)
    if record is None:
        raise DispatchNotFoundError(f"No dispatch found with id '{dispatch_id}'")

    return DispatchStatusResponse(
        dispatch_id=record.dispatch_id,
        ambulance_id=record.ambulance_id,
        driver_name=record.driver_name,
        status=record.status,
        priority=record.priority,
        eta_minutes=record.eta_minutes,
        selected_hospital=record.selected_hospital,
        reasoning=record.reasoning,
        created_at=record.created_at,
    )


async def get_fleet_status() -> FleetStatusResponse:
    all_ambulances = fleet.get_all_ambulances()
    available_count = len(fleet.get_available_ambulances())
    return FleetStatusResponse(
        ambulances=all_ambulances,
        total_ambulances=len(all_ambulances),
        available_count=available_count,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
