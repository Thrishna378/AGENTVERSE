"""
FastAPI entrypoint for Agent 1: Hospital Intelligence.

Run with:
    uvicorn app.main:app --reload --port 8001

This is deliberately its own small service (own port, own prefix) so that in
SwiftAid 2.0's full architecture it can be composed behind a gateway or
called directly by other agents without modification — matching the
event-driven, loosely-coupled goal in the spec.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agents.hospital.config import settings
from app.agents.hospital.models import HospitalIntelligenceRequest, HospitalIntelligenceResponse
from app.agents.hospital.services.hospital_intelligence import run_hospital_intelligence
from app.agents.hospital.services.osm_client import OSMUnavailableError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SwiftAid — Hospital Intelligence Agent",
    description="Finds, scores, and explains the best hospital match for an incoming emergency.",
    version="0.1.0",
)

# Wide-open CORS for hackathon-speed frontend iteration; tighten before prod.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": settings.service_name}


@app.post(
    f"{settings.api_prefix}/query",
    response_model=HospitalIntelligenceResponse,
)
async def query_hospital_intelligence(
    request: HospitalIntelligenceRequest,
) -> HospitalIntelligenceResponse:
    """
    Given a patient location and emergency profile, return hospitals ranked
    by a transparent, explainable recommendation score.
    """
    try:
        return await run_hospital_intelligence(request)
    except OSMUnavailableError as exc:
        # Should not normally surface here — the service layer already falls
        # back to simulated data — but guarded in case that contract breaks.
        logger.exception("Unexpected OSM failure reached the API layer")
        raise HTTPException(status_code=502, detail=f"Upstream map data unavailable: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in hospital intelligence query")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc
