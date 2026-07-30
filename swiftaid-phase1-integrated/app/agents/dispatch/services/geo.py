"""
Small, dependency-free geo utilities.

Deliberately re-implemented here rather than imported from Agent 1 — each
SwiftAid agent is a standalone microservice with no source-level
dependency on the others (see README "Independence from Agent 1/2").
"""
from __future__ import annotations

import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-circle distance between two points in kilometers.

    Good enough for "which ambulance is closest" ranking purposes in this
    simulation. A real deployment would swap this for a routed-distance
    call (road network, live traffic) without changing anything downstream
    of it — the seam is intentionally this one function.
    """
    earth_radius_km = 6371.0088

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(earth_radius_km * c, 3)
