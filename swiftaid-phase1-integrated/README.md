# SwiftAid — Integrated Prototype

One FastAPI project combining three independently-built agents:

- **Agent 1 — Hospital Intelligence** (`app/agents/hospital`)
- **Agent 2 — AI Triage Chatbot** (`app/agents/triage`)
- **Agent 3 — Ambulance Dispatch** (`app/agents/dispatch`)

No agent logic was rewritten. Each agent's `services/` and `models.py` are
byte-for-byte the same logic as the original project — the only change
made was re-pointing each agent's internal `from app....` imports to their
new home under `app.agents.<name>` so all three can live in one Python
process without their module names (`app.config`, `app.models`,
`app.services`) colliding with each other.

## Project layout

```
app/
  agents/
    hospital/    Agent 1, unmodified logic (config.py, models.py, services/, tests/)
    triage/      Agent 2, unmodified logic
    dispatch/    Agent 3, unmodified logic
  routers/
    emergency.py     the new POST /api/v1/emergency orchestrator endpoint
  models/
    emergency.py      request/response models for the orchestrator endpoint
  services/
    orchestrator.py    chains Agent 2 -> Agent 1 -> Agent 3
  static/
    index.html         single-page frontend (plain HTML/CSS/JS)
  main.py               integrated FastAPI app
requirements.txt
pytest.ini
```

## Run it

```
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open **http://127.0.0.1:8000/** for the frontend, or
**http://127.0.0.1:8000/docs** for the interactive API docs.

### Optional: real driving ETAs (OpenRouteService)

By default, Agent 1 (Hospital Intelligence) and Agent 3 (Ambulance
Dispatch) estimate distance/ETA with a haversine (straight-line) distance
and a fixed average speed. To get real road-network driving distance/ETA
instead, get a free API key at https://openrouteservice.org/dev/#/signup
and set it as an environment variable before starting the app:

```
export SWIFTAID_ORS_API_KEY=your-key-here          # Agent 1 (hospital)
export SWIFTAID_DISPATCH_ORS_API_KEY=your-key-here  # Agent 3 (dispatch)
```

If either key is unset, or a request to OpenRouteService fails for any
reason (rate limit, timeout, no network), that agent transparently falls
back to the existing haversine estimate — nothing crashes, and the
response includes a `distance_source` field (`"openrouteservice"` or
`"haversine_fallback"`) so the caller can tell which was used.

## Endpoints

All of each agent's original endpoints are preserved at their original
paths, exactly as they were in the standalone projects:

- `POST /api/v1/hospital-intelligence/query` — Agent 1
- `POST /api/v1/triage/analyze` / `POST /api/v1/triage/chat` — Agent 2
- `POST /api/v1/dispatch/request` / `GET /api/v1/dispatch/{dispatch_id}` — Agent 3
- `GET /api/v1/fleet/status` — Agent 3

Plus one new endpoint that chains all three:

- `POST /api/v1/emergency`

  ```json
  {
    "message": "My father has crushing chest pain and is sweating",
    "patient_location": { "latitude": 12.97, "longitude": 77.59 }
  }
  ```

  Returns:

  ```json
  {
    "request_id": "...",
    "triage": { "emergency_type": "...", "urgency": "...", "first_aid": [...], "reasoning": "...", "hospital_intelligence_payload": {...} },
    "hospital": { "name": "...", "distance_km": ..., "estimated_wait_minutes": ..., "confidence_percent": ..., "reasoning": "..." },
    "dispatch": { "dispatch_id": "...", "driver_name": "...", "eta_minutes": ..., "priority": "...", "equipment": [...], "reasoning": "...", "status": "..." },
    "timeline": { "first_aid": "...", "hospital": "...", "ambulance_eta": "9 minutes" }
  }
  ```

Health checks: `GET /health` (combined), plus
`GET /health/hospital-intelligence`, `GET /health/triage`, `GET /health/dispatch`
for each agent individually.

## Tests

Each agent's original test suite was moved alongside it (with the same
import-path fix applied) so it can still be run against the integrated
codebase:

```
pytest app/agents/hospital/tests
pytest app/agents/triage/tests
pytest app/agents/dispatch/tests
```

## Notes on the integration approach

- Each agent's own `main.py` still builds its own `FastAPI()` instance
  unchanged (so each agent remains independently runnable on its own port,
  exactly as designed). `app/main.py` pulls each sub-app's already-built
  routes into the single integrated app, rather than re-declaring any
  endpoint — so there is zero duplication of route logic.
- The one collision across the three agents was that each defines its own
  `GET /health` at the same path. Those three are kept reachable
  individually at `/health/<agent>`, and `/health` at the top level is a
  new combined check.
- `app/services/orchestrator.py` is the only code that is aware of all
  three agents at once — exactly the role each agent's own docstrings
  anticipated ("...leaves the actual call to whatever orchestrates the two
  agents"). It translates between each agent's independent
  `PatientLocation` / `EmergencyType` / `Severity` types, which were
  deliberately kept as separate classes per agent (matching field names
  and enum values, but no shared imports) — the orchestrator is where that
  wire contract gets stitched together.
