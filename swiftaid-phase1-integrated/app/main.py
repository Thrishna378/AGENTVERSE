"""
SwiftAid — integrated FastAPI entrypoint.

This app combines four independently-built microservices:
    - Agent 1: Hospital Intelligence    (app/agents/hospital)
    - Agent 2: AI Triage Chatbot        (app/agents/triage)
    - Agent 3: Ambulance Dispatch       (app/agents/dispatch)
    - Agent 4: Emergency Notification   (app/agents/notify)

Every endpoint each agent already exposed is preserved at its ORIGINAL
path (e.g. POST /api/v1/hospital-intelligence/query,
POST /api/v1/triage/analyze, POST /api/v1/dispatch/request,
GET /api/v1/fleet/status, POST /api/v1/notify, ...). None of the agents'
internal logic was changed — only their internal `from app....` imports
were re-pointed to their new location under `app.agents.<name>` so all
four can live in one process without module-name collisions.

On top of that, this file adds exactly ONE new endpoint:
    POST /api/v1/emergency
which chains Agent 2 -> Agent 1 -> Agent 3 -> Agent 4 (see
app/routers/emergency.py and app/services/orchestrator.py).

Run with:
    uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agents.dispatch.main import app as dispatch_app
from app.agents.hospital.main import app as hospital_app
from app.agents.notify.main import app as notify_app
from app.agents.triage.main import app as triage_app
from app.routers import emergency

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SwiftAid — AI Emergency Response System",
    description=(
        "Integrated prototype combining the Triage Chatbot, Hospital "
        "Intelligence, Ambulance Dispatch, and Emergency Notification agents "
        "behind one FastAPI app, plus a single orchestrator endpoint that "
        "chains all four."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Re-attach each agent's existing routes at their ORIGINAL paths.
#
# Each agent's own `main.py` builds its own `FastAPI()` instance (so it can
# still be run standalone on its own port, unmodified). To compose them into
# one process/one port without duplicating logic, we pull each sub-app's
# already-built route objects into this app's router as-is. The one
# exception is each agent's own "/health" (all three define it identically
# at the same path), which would silently shadow one another — those are
# skipped here and replaced with distinct health endpoints below.
# ---------------------------------------------------------------------------
_SUB_APPS = [
    ("hospital-intelligence", hospital_app),
    ("triage", triage_app),
    ("dispatch", dispatch_app),
    ("notify", notify_app),
]

for _name, _sub_app in _SUB_APPS:
    for _route in _sub_app.router.routes:
        if getattr(_route, "path", None) == "/health":
            continue
        app.router.routes.append(_route)


@app.get("/health")
async def health() -> dict:
    """Combined health check for the whole integrated service."""
    return {
        "status": "ok",
        "service": "swiftaid-integrated",
        "agents": {
            "hospital_intelligence": "ok",
            "triage": "ok",
            "dispatch": "ok",
            "notify": "ok",
        },
    }


def _find_health_endpoint(sub_app: FastAPI):
    for route in sub_app.router.routes:
        if getattr(route, "path", None) == "/health":
            return route.endpoint
    raise RuntimeError("Sub-app is missing its /health route")


_hospital_health = _find_health_endpoint(hospital_app)
_triage_health = _find_health_endpoint(triage_app)
_dispatch_health = _find_health_endpoint(dispatch_app)
_notify_health = _find_health_endpoint(notify_app)


@app.get("/health/hospital-intelligence")
async def health_hospital() -> dict:
    return await _hospital_health()


@app.get("/health/triage")
async def health_triage() -> dict:
    return await _triage_health()


@app.get("/health/dispatch")
async def health_dispatch() -> dict:
    return await _dispatch_health()


@app.get("/health/notify")
async def health_notify() -> dict:
    return await _notify_health()


# ---------------------------------------------------------------------------
# New: the single orchestrator endpoint (POST /api/v1/emergency)
# ---------------------------------------------------------------------------
app.include_router(emergency.router)

# ---------------------------------------------------------------------------
# Frontend: a single static page served at "/"
# ---------------------------------------------------------------------------
_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(_STATIC_DIR / "index.html")
