"""
FastAPI entrypoint for Agent 2: AI Emergency Triage Chatbot.

Run with:
    uvicorn app.main:app --reload --port 8002

An independent microservice, own port, own prefix — same reasoning as
Agent 1's entrypoint docstring: composable behind a gateway later, callable
by other agents without modification. This agent never calls Agent 1 (or
any other agent) directly; it only produces a typed, integration-ready
response (see `HospitalIntelligencePayload` in app/models.py).
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agents.triage.config import settings
from app.agents.triage.models import (
    TriageAnalyzeRequest,
    TriageAnalyzeResponse,
    TriageChatRequest,
    TriageChatResponse,
)
from app.agents.triage.services.triage_engine import TriageProcessingError, run_analyze, run_chat

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SwiftAid — AI Emergency Triage Chatbot",
    description=(
        "Understands natural-language emergency descriptions and converts them "
        "into structured triage information (category, urgency, first aid, and an "
        "Agent-1-ready hospital intelligence request)."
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
    f"{settings.api_prefix}/analyze",
    response_model=TriageAnalyzeResponse,
)
async def analyze(request: TriageAnalyzeRequest) -> TriageAnalyzeResponse:
    """
    Given a single free-text emergency description (and optional patient
    location), return the full structured triage analysis.
    """
    try:
        return await run_analyze(request)
    except TriageProcessingError as exc:
        logger.warning("Triage processing rejected request: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in triage analyze")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc


@app.post(
    f"{settings.api_prefix}/chat",
    response_model=TriageChatResponse,
)
async def chat(request: TriageChatRequest) -> TriageChatResponse:
    """
    Conversational entry point: same analysis as /analyze, plus a
    human-readable `reply` formatted for display in a chat UI.
    """
    try:
        return await run_chat(request)
    except TriageProcessingError as exc:
        logger.warning("Triage processing rejected chat message: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in triage chat")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc
