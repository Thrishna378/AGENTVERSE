"""
Thin async client around the Overpass API for fetching real hospital
locations from OpenStreetMap.

Design goals (per the SwiftAid reliability requirements):
  - Never let a slow/unreachable Overpass endpoint stall the app -> hard timeout.
  - Don't hammer a public API for near-identical queries -> in-memory TTL cache.
  - Transient failures shouldn't be fatal -> bounded retries with backoff.
  - Simulated fallback is a LAST resort, not a first response to one empty
    query -> a failed/empty attempt escalates the search radius before
    giving up, and a failed *endpoint* rotates to a mirror before giving
    up (see fetch_nearby_hospitals). Only when every radius has been tried
    against every configured endpoint does this module give up.
  - If all else fails, the caller (hospital_intelligence service) falls back
    to simulated data. This client only raises/returns-empty; it never
    fabricates data itself, keeping "real vs simulated" a clean separation
    of concerns.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx

from app.agents.hospital.config import settings
from app.agents.hospital.services.geo import haversine_km

logger = logging.getLogger(__name__)


class OSMUnavailableError(Exception):
    """Raised when Overpass cannot be reached or returns an unusable payload
    at EVERY configured endpoint, for EVERY radius step. A single endpoint
    failing, or a single radius coming back empty, is handled internally
    and does not raise this."""


@dataclass
class RawHospital:
    osm_id: str
    name: str
    latitude: float
    longitude: float
    address: str | None
    tagged_specialties: list[str]


class _TTLCache:
    """Minimal in-memory TTL cache keyed by rounded coordinates + radius."""

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._store: dict[str, tuple[float, list[RawHospital]]] = {}

    def get(self, key: str) -> list[RawHospital] | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: list[RawHospital]) -> None:
        self._store[key] = (time.monotonic() + self._ttl, value)


_cache = _TTLCache(settings.cache_ttl_seconds)


def _cache_key(lat: float, lon: float, radius_m: int) -> str:
    p = settings.cache_coord_precision
    return f"{round(lat, p)},{round(lon, p)}@{radius_m}"


def _all_endpoints() -> list[str]:
    """Primary endpoint first, then configured mirrors. Deduplicated,
    order-preserving, in case someone lists the primary as a mirror too."""
    seen: set[str] = set()
    ordered: list[str] = []
    for url in [settings.overpass_url, *settings.overpass_mirror_urls]:
        if url and url not in seen:
            seen.add(url)
            ordered.append(url)
    return ordered


def _build_overpass_query(lat: float, lon: float, radius_m: int) -> str:
    # Real-world hospitals are inconsistently tagged: most use
    # amenity=hospital, but some (especially outside a handful of
    # countries) only carry healthcare=hospital. Querying both — for
    # both nodes and ways — accepts the common OSM healthcare-related
    # tagging variants without loosening the search to non-hospital
    # facilities like clinics or doctors' offices, which wouldn't be an
    # appropriate emergency recommendation.
    return f"""
    [out:json][timeout:{int(settings.osm_request_timeout_seconds)}];
    (
      node["amenity"="hospital"](around:{radius_m},{lat},{lon});
      way["amenity"="hospital"](around:{radius_m},{lat},{lon});
      node["healthcare"="hospital"](around:{radius_m},{lat},{lon});
      way["healthcare"="hospital"](around:{radius_m},{lat},{lon});
    );
    out center tags;
    """.strip()


def _parse_specialties(tags: dict) -> list[str]:
    """OSM sometimes tags healthcare:speciality as a semicolon list."""
    raw = tags.get("healthcare:speciality", "")
    if not raw:
        return []
    return [s.strip() for s in raw.split(";") if s.strip()]


async def _fetch_once(
    client: httpx.AsyncClient, url: str, query: str, radius_m: int
) -> list[RawHospital]:
    """Runs the existing bounded-retry loop against a single Overpass
    endpoint at a single radius. Raises OSMUnavailableError if this one
    endpoint can't be reached/parsed after `osm_max_retries` retries.
    Returns a (possibly empty) hospital list on any successful HTTP 200
    with valid JSON — an empty list is a legitimate answer, not a failure."""
    last_error: Exception | None = None
    for attempt in range(1, settings.osm_max_retries + 2):  # +1 initial try
        start = time.monotonic()
        try:
            response = await client.post(url, data={"data": query})
            elapsed = time.monotonic() - start
            logger.info(
                "[LOC-TRACE][overpass-response] endpoint=%s radius_m=%d attempt=%d status=%d elapsed_s=%.2f",
                url, radius_m, attempt, response.status_code, elapsed,
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as parse_exc:
                logger.warning(
                    "[LOC-TRACE][overpass-parse-error] endpoint=%s radius_m=%d attempt=%d elapsed_s=%.2f body_preview=%r",
                    url, radius_m, attempt, elapsed, response.text[:300],
                )
                raise OSMUnavailableError(f"invalid JSON response: {parse_exc}") from parse_exc
            hospitals = _parse_overpass_response(payload)
            logger.info(
                "[LOC-TRACE][overpass-parsed] endpoint=%s radius_m=%d attempt=%d elements_in_payload=%d hospitals_after_filter=%d",
                url, radius_m, attempt, len(payload.get("elements", [])), len(hospitals),
            )
            return hospitals
        except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.TransportError) as exc:
            elapsed = time.monotonic() - start
            last_error = exc
            logger.warning(
                "[LOC-TRACE][overpass-failure] endpoint=%s radius_m=%d attempt=%d/%d elapsed_s=%.2f exc_type=%s: %s",
                url, radius_m, attempt, settings.osm_max_retries + 1, elapsed, type(exc).__name__, exc,
            )
            if attempt <= settings.osm_max_retries:
                await asyncio.sleep(settings.osm_retry_backoff_seconds * attempt)

    raise OSMUnavailableError(f"endpoint {url} unavailable after retries: {last_error}")


async def _fetch_at_radius(lat: float, lon: float, radius_m: int) -> list[RawHospital]:
    """Tries every configured Overpass endpoint (primary, then mirrors) at
    one radius. Rotates to the next endpoint only on a hard failure
    (timeout/network/HTTP/parse error) — an empty-but-successful response
    is returned as-is (radius escalation, not endpoint rotation, is the
    right response to "reached OSM fine, nothing there yet"). Raises
    OSMUnavailableError only if every endpoint failed outright."""
    query = _build_overpass_query(lat, lon, radius_m)
    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=settings.osm_request_timeout_seconds) as client:
        for url in _all_endpoints():
            try:
                return await _fetch_once(client, url, query, radius_m)
            except OSMUnavailableError as exc:
                last_error = exc
                logger.warning(
                    "[LOC-TRACE][overpass-endpoint-failed] endpoint=%s radius_m=%d — trying next endpoint if any: %s",
                    url, radius_m, exc,
                )
                continue
    raise OSMUnavailableError(f"all Overpass endpoints failed at radius {radius_m}m: {last_error}")


async def fetch_nearby_hospitals(lat: float, lon: float) -> list[RawHospital]:
    """
    Fetch hospitals near (lat, lon) from Overpass, escalating the search
    radius before giving up, and rotating endpoints on outright failure at
    each radius. Results are cached per (coordinate, radius) and sorted
    nearest-first.

    Raises OSMUnavailableError only if EVERY radius step failed outright
    against EVERY endpoint (e.g. total network outage). An empty result
    after exhausting every radius step is returned as `[]` — a real "OSM
    was reachable, there's just nothing tagged nearby" answer — and the
    caller (hospital_intelligence) is responsible for treating that as the
    `empty_result` fallback reason, distinct from OSM being unreachable.
    """
    last_error: Exception | None = None
    for radius_m in settings.osm_search_radius_steps_meters:
        key = _cache_key(lat, lon, radius_m)
        cached = _cache.get(key)
        if cached is not None:
            logger.info(
                "[LOC-TRACE][osm-cache-hit] key=%s lat=%s lon=%s radius_m=%d cached_count=%d",
                key, lat, lon, radius_m, len(cached),
            )
            if cached:
                return cached
            continue  # cached empty result for this radius -> still escalate

        logger.info(
            "[LOC-TRACE][overpass-query] lat=%s lon=%s radius_m=%d endpoints=%s timeout_s=%s",
            lat, lon, radius_m, _all_endpoints(), settings.osm_request_timeout_seconds,
        )
        try:
            hospitals = await _fetch_at_radius(lat, lon, radius_m)
        except OSMUnavailableError as exc:
            last_error = exc
            logger.warning(
                "[LOC-TRACE][radius-escalation] radius_m=%d failed outright, trying next radius if any: %s",
                radius_m, exc,
            )
            continue

        if hospitals:
            hospitals = _rank_and_cap(lat, lon, hospitals)
            _cache.set(key, hospitals)
            return hospitals

        logger.info(
            "[LOC-TRACE][radius-escalation] radius_m=%d reached OSM successfully but found 0 hospitals — "
            "trying a wider radius if any remain",
            radius_m,
        )
        _cache.set(key, [])  # remember the empty result at this radius for the TTL window

    if last_error is not None:
        raise OSMUnavailableError(
            f"Overpass unavailable after trying every radius step {settings.osm_search_radius_steps_meters} "
            f"and every endpoint: {last_error}"
        )
    return []  # every radius step succeeded but found nothing at all


def _rank_and_cap(lat: float, lon: float, hospitals: list[RawHospital]) -> list[RawHospital]:
    """Sort nearest-first and cap the raw candidate list so a wide-radius
    query in a dense city doesn't hand the scorer hundreds of entries."""
    hospitals.sort(key=lambda h: haversine_km(lat, lon, h.latitude, h.longitude))
    return hospitals[: settings.osm_max_raw_candidates]


def _parse_overpass_response(payload: dict) -> list[RawHospital]:
    hospitals: list[RawHospital] = []
    seen_ids: set[str] = set()
    for element in payload.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name")
        if not name:
            continue  # skip unnamed facilities; not useful to a paramedic

        osm_id = f"{element.get('type', 'node')}/{element.get('id')}"
        if osm_id in seen_ids:
            # The query's two tag clauses (amenity=hospital / healthcare=hospital)
            # can both match the same element; de-dupe by OSM id.
            continue

        # Nodes have lat/lon directly; ways/relations return a "center" object.
        lat = element.get("lat") or element.get("center", {}).get("lat")
        lon = element.get("lon") or element.get("center", {}).get("lon")
        if lat is None or lon is None:
            continue

        address_parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:street"),
            tags.get("addr:city"),
        ]
        address = " ".join(p for p in address_parts if p) or None

        seen_ids.add(osm_id)
        hospitals.append(
            RawHospital(
                osm_id=osm_id,
                name=name,
                latitude=lat,
                longitude=lon,
                address=address,
                tagged_specialties=_parse_specialties(tags),
            )
        )
    return hospitals
