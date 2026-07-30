# SwiftAid Notify — Agent 4: Emergency Notification

Independent FastAPI microservice that notifies family members, emergency
contacts, and the receiving hospital once an ambulance has been
dispatched. It sits at the end of the SwiftAid pipeline:

```
SwiftAid Sense (Agent 2, Triage)
        ↓
SwiftAid Match (Agent 1, Hospital Intelligence)
        ↓
SwiftAid Dispatch (Agent 3, Ambulance Dispatch)
        ↓
SwiftAid Notify (Agent 4, this service)
```

This agent does not diagnose patients, choose hospitals, or select
ambulances. Its only job is secure, reliable emergency communication once
those decisions have already been made elsewhere.

## Architecture

```
app/agents/notify/
  config.py            Settings: service name, prefix, tracking URL base, max_retries
  models.py             Pydantic v2 request/response/log models — no bare dicts anywhere
  main.py                FastAPI app: GET /health, POST /api/v1/notify, GET .../history
  services/
    message_builder.py   Builds SMS / WhatsApp / hospital-alert text (pure functions)
    delivery.py           Simulated send + retry logic (deterministic, provider-agnostic)
    tracking.py            Deterministic tracking-ID + request-ID generation
    logger.py               In-memory communication log / history store
    notification_service.py Orchestrates the above into one /notify call
  tests/
    conftest.py            Resets in-memory state before/after every test
    test_message_builder.py
    test_delivery.py
    test_tracking.py
    test_logger.py
    test_notification_service.py
    test_api.py             Full end-to-end HTTP tests
```

Same layering as Agents 1-3: a thin `main.py` route layer, one
orchestration function (`notification_service.run_notify`) that calls
several single-purpose service modules, and Pydantic models everywhere
instead of dictionaries. This agent does **not** import from any other
agent's codebase — it only agrees on a shared wire contract (the shape of
`hospital` and `ambulance` in `NotifyRequest` intentionally mirrors what
Agent 1 selects and Agent 3 returns), the same pattern Agent 3 used for
Agents 1 and 2.

## Why simulated delivery

Per the project brief, this is a hackathon prototype: no Twilio, WhatsApp
Business API, Firebase, or other paid messaging provider is called.
Instead, `services/delivery.py` simulates delivery outcomes
deterministically (see below), while `services/message_builder.py`
generates the exact text a real provider call would receive. Swapping in
a real provider later means changing the inside of
`delivery.send_notification` / `send_hospital_alert` only — nothing else
in the pipeline needs to move.

## API

### `GET /health`

```json
{"status": "ok", "service": "swiftaid-notify"}
```

### `POST /api/v1/notify`

Request:

```json
{
  "patient_name": "John Doe",
  "emergency_type": "cardiac",
  "urgency": "critical",
  "hospital": {"hospital_id": "HSP001", "name": "PSG Hospitals", "address": "Peelamedu, Coimbatore"},
  "ambulance": {"ambulance_id": "ALS-07", "driver_name": "Ravi Kumar", "eta_minutes": 6},
  "emergency_contacts": [
    {"name": "Priya", "relation": "Mother", "phone": "+919999999999"},
    {"name": "Arun", "relation": "Brother", "phone": "+918888888888"}
  ]
}
```

Response:

```json
{
  "request_id": "NTF-20260728-001",
  "tracking_url": "https://swiftaid.live/track/7F3A9C",
  "notifications": [
    {"recipient": "Mother", "channel": "SMS", "status": "sent", "attempts": 1, "reason": null},
    {"recipient": "Mother", "channel": "WhatsApp", "status": "sent", "attempts": 1, "reason": null},
    {"recipient": "Brother", "channel": "SMS", "status": "sent", "attempts": 1, "reason": null},
    {"recipient": "Brother", "channel": "WhatsApp", "status": "sent", "attempts": 1, "reason": null},
    {"recipient": "Hospital", "channel": "Hospital Alert", "status": "sent", "attempts": 1, "reason": null}
  ],
  "summary": {"contacts_notified": 2, "hospital_notified": true, "ambulance_eta": 6},
  "generated_at": "2026-07-28T12:00:00+00:00"
}
```

`emergency_contacts` may be an empty list (or omitted — it defaults to
empty) if none are on file; the hospital is still notified either way.

### `GET /api/v1/notify/{request_id}/history`

Returns the full communication log for a previous notify call (every
attempt, its channel, status, retry count, timestamp, and a message
preview) — an unknown `request_id` returns an empty `entries` list rather
than a 404, since "no history yet" is a normal state for a fresh service.

## Tracking links

`https://swiftaid.live/track/<ID>` where `<ID>` is a 6-character
uppercase hash derived from the patient name, hospital ID, ambulance ID,
and this call's request ID. Deterministic (same inputs -> same link,
useful for tests and demos) without needing a real short-link service or
authentication, per the brief.

## Delivery status & retry logic

Every notification is one of `pending` / `sent` / `failed` / `retrying`.
A well-formed phone number (loose E.164 check: `+` followed by 8-15
digits) always sends successfully on the first attempt. A malformed
phone number is retried up to `max_retries` (default 3) times and then
marked `failed` with a `reason` — this never raises an exception or
crashes the endpoint; a bad contact simply shows up as a failed
notification in the response. The hospital alert channel is treated as
an always-reachable internal system in this simulation, so it always
succeeds.

## Error handling

- Missing `hospital`, `ambulance`, or `patient_name` -> `422` (Pydantic validation)
- Invalid `emergency_type` / `urgency` enum value -> `422`
- Empty `emergency_contacts` -> `200`, `contacts_notified: 0`, hospital still notified
- Invalid phone number on a contact -> `200`, that contact's notifications marked `failed`, everything else unaffected
- Any unexpected internal error -> `500` with a generic message (never a raw stack trace)

## Testing

74 pytest tests across six files, covering the health endpoint, the
happy path, invalid phone numbers, empty contact lists, tracking-link
generation and determinism, retry logic, message formatting for all
three channels, hospital notifications, logging/history, delivery
status values, and malformed/invalid payloads.

```
pip install -r requirements.txt   # from the project root
pytest app/agents/notify -v
```

All tests are deterministic — no network calls, no timing dependence,
no randomness — so repeated runs always produce identical results.

## Running standalone

```
uvicorn app.agents.notify.main:app --reload --port 8004
```

Then `http://127.0.0.1:8004/docs` for interactive API docs.

## Integration

This service is designed to be called immediately after Agent 3
(Ambulance Dispatch) succeeds, by an orchestrator that already has the
selected hospital (Agent 1), the dispatched ambulance (Agent 3), and the
patient's emergency contacts. It does not call any other agent itself,
and no existing agent's code was modified to build it — it is added
purely as a new, independent sibling under `app/agents/`.
