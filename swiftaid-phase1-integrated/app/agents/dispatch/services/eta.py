"""
Estimated time of arrival, derived from distance and a fixed average
traffic speed.

Pure function, no I/O, no randomness — same "explainability first"
principle as Agent 1's scoring.py: every minute in the response can be
traced back to distance, speed, and turnout time, all visible in
app/config.py.
"""
from __future__ import annotations

import math

from app.agents.dispatch.config import settings


def estimate_eta_minutes(distance_km: float) -> int:
    """
    ETA = crew turnout time + (distance / average traffic speed).

    Rounded up (ceil) rather than to nearest — under-promising an ETA to a
    dispatcher is worse than over-promising one, and paramedics plan
    around a "no later than" number.
    """
    if distance_km <= 0:
        return max(1, math.ceil(settings.dispatch_turnout_minutes))

    travel_minutes = (distance_km / settings.average_traffic_speed_kmph) * 60
    total_minutes = settings.dispatch_turnout_minutes + travel_minutes
    return max(1, math.ceil(total_minutes))
