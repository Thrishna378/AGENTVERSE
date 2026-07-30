"""
Real driving distance/ETA via OpenRouteService, with a graceful fallback
to the existing haversine + fixed-speed model (services/eta.py) whenever
ORS isn't configured or isn't reachable.

Mirrors app/agents/hospital/services/routing.py's shape (each agent stays
independent per project convention — see README "Independence from
Agent 1/2" — so this is a small, deliberate duplication rather than a
shared import across agents).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import httpx

from app.agents.dispatch.config import settings
from app.agents.dispatch.services.eta import estimate_eta_minutes
from app.agents.dispatch.services.geo import haversine_km

logger = logging.getLogger(__name__)


@dataclass
class RouteEstimate:
    distance_km: float
    duration_minutes: int
    source: str  # "openrouteservice" or "haversine_fallback"


def _fallback(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteEstimate:
    distance_km = haversine_km(lat1, lon1, lat2, lon2)
    return RouteEstimate(
        distance_km=distance_km,
        duration_minutes=estimate_eta_minutes(distance_km),
        source="haversine_fallback",
    )


async def get_route_estimate(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteEstimate:
    """Real road distance/duration between the ambulance and the patient.
    Never raises — falls back to the haversine + fixed-speed estimate if
    no ORS key is configured or the request fails for any reason."""
    if not settings.ors_api_key:
        return _fallback(lat1, lon1, lat2, lon2)

    headers = {"Authorization": settings.ors_api_key}
    params = {"start": f"{lon1},{lat1}", "end": f"{lon2},{lat2}"}
    try:
        async with httpx.AsyncClient(timeout=settings.ors_request_timeout_seconds) as client:
            response = await client.get(settings.ors_base_url, headers=headers, params=params)
            response.raise_for_status()
            payload = response.json()
        summary = payload["features"][0]["properties"]["summary"]
        distance_km = round(summary["distance"] / 1000, 3)
        duration_minutes = max(1, math.ceil(summary["duration"] / 60))
        return RouteEstimate(distance_km=distance_km, duration_minutes=duration_minutes, source="openrouteservice")
    except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.TransportError, KeyError, IndexError, ValueError) as exc:
        logger.warning("OpenRouteService unavailable, using haversine fallback: %s", exc)
        return _fallback(lat1, lon1, lat2, lon2)
