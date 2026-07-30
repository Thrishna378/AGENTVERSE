"""
FastAPI entrypoint for Agent 4: Emergency Notification.

Run with:
    uvicorn app.agents.notify.main:app --reload --port 8004

An independent microservice, own port, own prefix — same reasoning as
Agents 1-3's entrypoint docstrings: composable behind a gateway later,
callable by other agents without modification. This agent never calls
Agents 1-3 directly; it only accepts the hospital + ambulance + contact
info an orchestrator (or a direct caller) hands it (see
app/agents/notify/models.py `NotifyRequest`, intentionally shaped to
accept Agent 1's selected hospital and Agent 3's dispatch result almost
as-is).

Its only responsibility is secure, reliable emergency communication — it
does not diagnose patients (Agent 2), choose hospitals (Agent 1), or pick
ambulances (Agent 3).
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agents.notify.config import settings
from app.agents.notify.models import NotificationHistoryResponse, NotifyRequest, NotifyResponse
from app.agents.notify.services.notification_service import NotifyProcessingError, get_notification_history, run_notify

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SwiftAid — Emergency Notification Agent",
    description=(
        "Notifies family members, emergency contacts, and the receiving "
        "hospital once an ambulance has been dispatched: message "
        "generation, simulated multi-channel delivery with retries, a "
        "live tracking link, and full communication logs."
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


@app.post(settings.notify_prefix, response_model=NotifyResponse)
async def notify(request: NotifyRequest) -> NotifyResponse:
    """
    Given a dispatched ambulance, the receiving hospital, and a list of
    emergency contacts, generate and "send" every notification, and
    return a tracking link plus a per-notification delivery report.

    Never raises for foreseeable bad input (an unreachable phone number,
    an empty contact list) — those degrade to individual `failed`
    entries / a lower `contacts_notified` count rather than an error.
    """
    try:
        return await run_notify(request)
    except NotifyProcessingError as exc:
        logger.warning("Notify request rejected: %s", exc)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error in notify request")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc


@app.get(f"{settings.notify_prefix}/{{request_id}}/history", response_model=NotificationHistoryResponse)
async def notification_history(request_id: str) -> NotificationHistoryResponse:
    """Communication log for a previously submitted notify request."""
    try:
        entries = await get_notification_history(request_id)
        return NotificationHistoryResponse(request_id=request_id, entries=entries)
    except Exception as exc:  # noqa: BLE001 — top-level safety net for a demo service
        logger.exception("Unhandled error fetching notification history")
        raise HTTPException(status_code=500, detail="Internal error processing request") from exc
