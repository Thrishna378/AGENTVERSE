"""
Real driving distance/ETA via OpenRouteService (built on OpenStreetMap road
data), with a graceful fallback to the existing haversine + fixed-speed
estimate whenever ORS isn't configured or isn't reachable.

Mirrors `osm_client.py`'s shape on purpose: a small dataclass result, a
hard timeout, and a caller that never raises for "this is just
unavailable" — only OSMUnavailableError-style problems are exceptional
there; here, "no key" or "request failed" is an expected, common case
(most demo/hackathon environments won't have an ORS key configured), so
this module degrades silently to the haversine estimate rather than
throwing.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import httpx

from app.agents.hospital.config import settings
from app.agents.hospital.services.geo import haversine_km

logger = logging.getLogger(__name__)


@dataclass
class RouteEstimate:
    distance_km: float
    duration_minutes: int
    source: str  # "openrouteservice" or "haversine_fallback"


def _fallback(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteEstimate:
    distance_km = haversine_km(lat1, lon1, lat2, lon2)
    duration_minutes = max(1, math.ceil((distance_km / settings.ors_fallback_speed_kmph) * 60))
    return RouteEstimate(distance_km=distance_km, duration_minutes=duration_minutes, source="haversine_fallback")


async def get_route_estimate(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteEstimate:
    """
    Real road distance/duration between two points. Falls back to a
    straight-line estimate (never raises) if no ORS key is configured or
    the request fails for any reason — callers can always use the result.
    """
    if not settings.ors_api_key:
        return _fallback(lat1, lon1, lat2, lon2)

    headers = {"Authorization": settings.ors_api_key}
    params = {
        "start": f"{lon1},{lat1}",
        "end": f"{lon2},{lat2}",
    }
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
