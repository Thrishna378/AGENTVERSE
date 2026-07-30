"""
Centralized configuration for the Hospital Intelligence Agent.

Kept as a single Settings object (rather than scattered constants) so that
every tunable — timeouts, scoring weights, cache TTL — has one obvious home.
Future agents can import this same pattern without colliding with these values.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Service identity ---
    service_name: str = "swiftaid-hospital-intelligence"
    api_prefix: str = "/api/v1/hospital-intelligence"

    # --- OpenStreetMap / Overpass ---
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    # Additional public Overpass mirrors, tried in order ONLY when the
    # primary endpoint above fails outright (timeout / network / HTTP
    # error) at a given radius. Rotating mirrors buys resilience against
    # one shared, rate-limited instance being temporarily down without
    # requiring any API key or paid service. If you have a self-hosted or
    # dedicated Overpass instance, put it first in this list (or replace
    # `overpass_url` with it) for the most reliable results.
    overpass_mirror_urls: list[str] = [
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass.openstreetmap.ru/api/interpreter",
    ]
    nominatim_url: str = "https://nominatim.openstreetmap.org/reverse"
    # Searched in order, smallest first: an empty result at 5km retries at
    # 10km/20km/50km before we give up on OSM entirely. This is what
    # "don't immediately enter simulation mode after one unsuccessful
    # query" means in practice — a real hospital 12km away must not lose
    # to a simulated one 2km away just because we only tried 8km.
    osm_search_radius_steps_meters: list[int] = [5000, 10000, 20000, 50000]
    # overpass-api.de is a shared, rate-limited public mirror, not a dedicated
    # endpoint — its own response time regularly exceeds 4s under load,
    # independent of the caller's own network. A too-tight timeout here reads
    # as "OSM unavailable" and silently triggers the simulated fallback (see
    # hospital_intelligence._collect_candidates) even when Overpass is fine,
    # just slow. Raised from 4.0s -> 8.0s; if you still see frequent fallback
    # in the [LOC-TRACE] logs with reason=timeout, either raise this further
    # or switch to a dedicated/self-hosted Overpass instance.
    osm_request_timeout_seconds: float = 8.0
    # Retries are per (radius, endpoint) combination — with 4 radius steps
    # and up to 3 endpoints, a single hospital search can make up to
    # 4 * 3 * (osm_max_retries + 1) attempts in the worst case (total
    # network outage) before falling back. Kept at 1 (not the previous 2)
    # so that worst case stays bounded now that radius/endpoint already
    # provide their own retry surface.
    osm_max_retries: int = 1
    osm_retry_backoff_seconds: float = 0.5
    # Raw OSM results are sorted by distance and truncated to this many
    # before scoring — keeps a 50km-radius query in a dense city from
    # handing the scorer hundreds of candidates.
    osm_max_raw_candidates: int = 25

    # --- Caching (avoid hammering Overpass for nearby-identical queries) ---
    cache_ttl_seconds: int = 300
    cache_coord_precision: int = 3  # ~110m grid, enough to reuse cache entries

    # --- Result shaping ---
    max_hospitals_returned: int = 5

    # --- OpenRouteService (real driving distance/ETA, replaces the
    # straight-line haversine estimate for the hospitals actually shown to
    # the user). Requires a free API key from https://openrouteservice.org/ —
    # if unset, or if a request fails, callers transparently fall back to
    # the haversine distance + a fixed average speed. See services/routing.py.
    ors_api_key: str = ""
    ors_base_url: str = "https://api.openrouteservice.org/v2/directions/driving-car"
    ors_request_timeout_seconds: float = 4.0
    ors_fallback_speed_kmph: float = 30.0  # used only when ORS is unavailable

    # --- Scoring weights (must sum to 1.0; validated at startup) ---
    weight_distance: float = 0.30
    weight_bed_availability: float = 0.25
    weight_icu_availability: float = 0.20
    weight_wait_time: float = 0.15
    weight_specialist_match: float = 0.10

    class Config:
        env_prefix = "SWIFTAID_"


settings = Settings()

_weight_sum = (
    settings.weight_distance
    + settings.weight_bed_availability
    + settings.weight_icu_availability
    + settings.weight_wait_time
    + settings.weight_specialist_match
)
assert abs(_weight_sum - 1.0) < 1e-6, f"Scoring weights must sum to 1.0, got {_weight_sum}"
