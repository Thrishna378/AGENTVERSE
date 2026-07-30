"""
FastAPI entrypoint for Agent 3: Ambulance Dispatch & Fleet Intelligence.

Run with:
    uvicorn app.main:app --reload --port 8003

An independent microservice, own port, own prefixes — same reasoning as
Agent 1's and Agent 2's entrypoint docstrings: composable behind a gateway
later, callable by other agents without modification. This agent never
calls Agent 1 or Agent 2 directly; it only accepts the hospital selection
and triage context an orchestrator hands it (see app/models.py
`DispatchRequest`, which is intentionally shaped to accept Agent 1's
`ScoredHospital` fields plus Agent 2's `emergency_type`/`severity` almost
as-is).
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agents.dispatch.config import settings
from app.agents.dispatch.models import DispatchRequest, DispatchResponse, DispatchStatusResponse, FleetStatusResponse
from app.agents.dispatch.services.dispatch_engine import (
    DispatchNotFoundError,
    NoAmbulanceAvailableError,
    get_dispatch_status,
    get_fleet_status,
    run_dispatch,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SwiftAid — Ambulance Dispatch & Fleet Intelligence Agent",
    description=(
        "Decides how emergency responders reach the patient after the best hospital "
        "has been selected: priority assignment, best-ambulance selection, ETA "
        "estimation, dispatch instructions, and status tracking."
    ),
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
    f"{settings.dispatch_prefix}/request",
    response_model=DispatchResponse,
)
async def request_dispatch(request: DispatchRequest) -> DispatchResponse:
    """
    Given the hospital Agent 1 selected, the patient's location, and the
    emergency profile, select the best available ambulance and return
    dispatch instructions.
    """
    try:
        return await run_dispatch(request)
    except NoAmbulanceAvailableError as exc:
        logger.warning("Dispatch request rejected: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in dispatch request")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc


@app.get(
    f"{settings.dispatch_prefix}/{{dispatch_id}}",
    response_model=DispatchStatusResponse,
)
async def dispatch_status(dispatch_id: str) -> DispatchStatusResponse:
    """Look up a previously created dispatch by its dispatch_id."""
    try:
        return await get_dispatch_status(dispatch_id)
    except DispatchNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error fetching dispatch status")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc


@app.get(
    f"{settings.fleet_prefix}/status",
    response_model=FleetStatusResponse,
)
async def fleet_status() -> FleetStatusResponse:
    """Full fleet snapshot: every ambulance, its status, and availability count."""
    try:
        return await get_fleet_status()
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error fetching fleet status")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc
