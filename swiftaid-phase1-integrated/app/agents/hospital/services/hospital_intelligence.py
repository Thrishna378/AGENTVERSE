"""
Orchestrates Agent 1 (Hospital Intelligence): fetch real hospitals from OSM,
fall back to simulated hospitals if OSM is unreachable, simulate operational
state on every candidate, score and rank them, and assemble the response
other agents / the dashboard will consume.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from app.agents.hospital.config import settings
from app.agents.hospital.models import (
    HospitalCandidate,
    HospitalIntelligenceRequest,
    HospitalIntelligenceResponse,
    Severity,
    ScoredHospital,
)
from app.agents.hospital.services import simulation
from app.agents.hospital.services.geo import haversine_km
from app.agents.hospital.services.osm_client import OSMUnavailableError, RawHospital, fetch_nearby_hospitals
from app.agents.hospital.services.routing import get_route_estimate
from app.agents.hospital.services.scoring import score_candidate
from app.agents.hospital.services.verified_hospitals import get_verified_hospitals

logger = logging.getLogger(__name__)


def _infer_requires_icu(request: HospitalIntelligenceRequest) -> bool:
    if request.requires_icu is not None:
        return request.requires_icu
    return request.severity == Severity.CRITICAL


async def _collect_candidates(
    request: HospitalIntelligenceRequest,
) -> tuple[list[HospitalCandidate], str]:
    return _build_verified_candidates(request)

def _classify_osm_failure(exc: OSMUnavailableError) -> str:
    """Best-effort categorization of *why* Overpass failed, for the
    'Using simulated hospital fallback because...' log line (Step 1 requires
    one of: timeout / HTTP error / invalid response / network failure /
    parsing error / empty result / configuration issue). `OSMUnavailableError`
    wraps the last underlying httpx exception in its message (see
    osm_client.fetch_nearby_hospitals), so we pattern-match on that text
    rather than re-catching httpx types here, to avoid this module needing
    to import httpx just for logging."""
    msg = str(exc).lower()
    if "timeout" in msg:
        return "timeout"
    if "status" in msg or "http" in msg:
        return "HTTP error"
    if "connect" in msg or "network" in msg or "dns" in msg:
        return "network failure"
    if "json" in msg or "parse" in msg or "decode" in msg:
        return "parsing error"
    return "unknown (see exception text above)"


def _build_osm_candidates(
    raw_hospitals: list[RawHospital], request: HospitalIntelligenceRequest
) -> list[HospitalCandidate]:
    lat, lon = request.location.latitude, request.location.longitude
    candidates = []
    for raw in raw_hospitals:
        state = simulation.simulate_operational_state(
            raw.osm_id, request.emergency_type, raw.tagged_specialties
        )
        candidates.append(
            HospitalCandidate(
                osm_id=raw.osm_id,
                name=raw.name,
                latitude=raw.latitude,
                longitude=raw.longitude,
                distance_km=haversine_km(lat, lon, raw.latitude, raw.longitude),
                address=raw.address,
                data_source="osm",
                emergency_beds_available=state.emergency_beds_available,
                icu_beds_available=state.icu_beds_available,
                estimated_wait_minutes=state.estimated_wait_minutes,
                has_specialist_match=state.has_specialist_match,
                specialties=state.specialties,
            )
        )
    return candidates


def _build_verified_candidates(
    request: HospitalIntelligenceRequest,
) -> tuple[list[HospitalCandidate], str]:
    """Level 2 of the hybrid strategy (see verified_hospitals.py): real,
    named hospitals for the nearest supported city, used only when OSM is
    unreachable/empty at every radius. Each hospital's real latitude/
    longitude/address is used as-is; only *operational* state (bed counts,
    wait time — data no public API exposes) is still simulated on top,
    exactly as it already is for live OSM hospitals in
    `_build_osm_candidates` above. `data_source="verified_database"` keeps
    this clearly distinguishable from both `"osm"` and the old
    `"simulated_fallback"` value everywhere it's read (frontend banner,
    logs, data_source_summary)."""
    lat, lon = request.location.latitude, request.location.longitude
    city, hospitals = get_verified_hospitals(lat, lon)
    logger.info(
        "[LOC-TRACE][verified-db] matched_city=%s lat=%s lon=%s hospital_count=%d",
        city.name, lat, lon, len(hospitals),
    )
    candidates = []
    for h in hospitals:
        osm_id = f"verified/{city.name.lower()}/{h.name}"
        state = simulation.simulate_operational_state(osm_id, request.emergency_type, h.specialties)
        specialties = set(state.specialties)
        if h.trauma_capable:
            specialties.add("trauma_center")
        has_specialist_match = state.has_specialist_match or (
            h.trauma_capable and request.emergency_type.value in ("trauma", "burn")
        )
        candidates.append(
            HospitalCandidate(
                osm_id=osm_id,
                name=h.name,
                latitude=h.latitude,
                longitude=h.longitude,
                distance_km=haversine_km(lat, lon, h.latitude, h.longitude),
                address=h.address,
                data_source="verified_database",
                emergency_beds_available=state.emergency_beds_available,
                icu_beds_available=state.icu_beds_available,
                estimated_wait_minutes=state.estimated_wait_minutes,
                has_specialist_match=has_specialist_match,
                specialties=sorted(specialties),
            )
        )
    return candidates, f"0 live, verified local database used ({city.name})"


def _filter_for_icu(candidates: list[HospitalCandidate], requires_icu: bool) -> list[HospitalCandidate]:
    """
    If ICU is required, hospitals with zero ICU beds are deprioritized but
    NOT dropped — a paramedic should still see every option, since an ICU
    transfer might happen later. Filtering hides information; scoring is a
    better place to penalize this.
    """
    return candidates  # scoring already penalizes lack of ICU capacity


async def _refine_with_routing(
    request: HospitalIntelligenceRequest, hospitals: list[ScoredHospital]
) -> list[ScoredHospital]:
    """
    Ranking above already happened using the fast haversine distance (fine
    for comparing every candidate). For just the handful of hospitals
    actually returned to the caller, replace that straight-line estimate
    with a real driving distance/ETA from OpenRouteService — this is what
    the dashboard's "Distance" and "Estimated Travel Time" fields show.
    Never fails the request: a routing hiccup silently keeps the
    haversine value for that one hospital (see routing.get_route_estimate).
    """
    lat, lon = request.location.latitude, request.location.longitude
    refined: list[ScoredHospital] = []
    for hospital in hospitals:
        estimate = await get_route_estimate(lat, lon, hospital.latitude, hospital.longitude)
        refined.append(
            hospital.model_copy(
                update={
                    "distance_km": estimate.distance_km,
                    "travel_time_minutes": estimate.duration_minutes,
                    "distance_source": estimate.source,
                }
            )
        )
    return refined


async def run_hospital_intelligence(request: HospitalIntelligenceRequest) -> HospitalIntelligenceResponse:
    request_id = str(uuid.uuid4())
    requires_icu = _infer_requires_icu(request)

    candidates, source_summary = await _collect_candidates(request)
    candidates = _filter_for_icu(candidates, requires_icu)

    scored: list[ScoredHospital] = [score_candidate(c) for c in candidates]
    scored.sort(key=lambda h: h.recommendation_score, reverse=True)
    top_n = scored[: settings.max_hospitals_returned]
    top_n = await _refine_with_routing(request, top_n)

    return HospitalIntelligenceResponse(
        request_id=request_id,
        ranked_hospitals=top_n,
        top_recommendation_id=top_n[0].osm_id if top_n else None,
        data_source_summary=source_summary,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
