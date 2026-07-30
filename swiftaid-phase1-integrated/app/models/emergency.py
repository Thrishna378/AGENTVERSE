"""
Data contracts for the SwiftAid orchestrator's master endpoint
(POST /api/v1/emergency).

These models describe ONLY the request/response shape of the orchestrator
itself. They deliberately do not replace or duplicate any of the four
agents' own models — the orchestrator's response simply nests each agent's
existing, unmodified response objects (see app/services/orchestrator.py).

`EmergencyContactInput` and `NotificationStatus` are the two additions for
SwiftNotify (Agent 4) integration:
  - `EmergencyContactInput` lets a caller optionally supply family /
    emergency-contact details on the shared `EmergencyRequest`, the same way
    `patient_location` is already optional. Kept as this module's own model
    (not imported from `app.agents.notify.models`) for the same reason
    `PatientLocation` here is independent of each agent's own location
    model: the orchestrator's public contract stays stable even if an
    agent's internal shape changes. `app/services/orchestrator.py` is where
    the translation into Agent 4's `EmergencyContact` happens.
  - `NotificationStatus` is the orchestrator-level summary of Agent 4's
    result (or of Agent 4 having failed) that the frontend's Emergency
    Summary panel reads directly.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.agents.dispatch.models import DispatchResponse
from app.agents.hospital.models import ScoredHospital
from app.agents.triage.models import TriageAnalysis


class PatientLocation(BaseModel):
    """Location the patient (or caller) is reporting from."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class EmergencyContactInput(BaseModel):
    """A family member / emergency contact to notify, as supplied by the
    caller. All optional-at-the-list-level: an emergency with no known
    contacts on file is normal (see Agent 4's own README), not an error."""
    name: str = Field(..., min_length=1)
    relation: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=1)


class EmergencyRequest(BaseModel):
    """Input to the master orchestrator endpoint."""
    message: str = Field(..., min_length=1, max_length=2000)
    patient_location: Optional[PatientLocation] = None
    # Both optional: today's frontend composer doesn't collect them, so the
    # orchestrator falls back to sensible defaults (see orchestrator.py) —
    # this is what lets SwiftNotify always receive well-formed data instead
    # of missing/empty fields, without requiring a chatbot/UI redesign.
    patient_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    emergency_contacts: list[EmergencyContactInput] = Field(default_factory=list)

    @field_validator("message")
    @classmethod
    def message_must_have_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must contain non-whitespace text")
        return v


class Timeline(BaseModel):
    """Human-readable summary of the four pipeline stages, for the frontend."""
    first_aid: str
    hospital: str
    ambulance_eta: str
    notify: str


class NotificationStatus(BaseModel):
    """Orchestrator-level summary of SwiftNotify's result. Always present
    on a successful /api/v1/emergency response — even when notification
    delivery itself failed, since "the patient's ambulance was still
    dispatched" must never be hidden behind a notification problem."""
    status: str
    family_status: str
    hospital_status: str
    tracking_id: Optional[str] = None
    tracking_url: Optional[str] = None
    last_updated: str


class EmergencyResponse(BaseModel):
    """
    Combined result of running Agent 2 -> Agent 1 -> Agent 3 -> Agent 4 in
    sequence.

    Each of `triage`, `hospital`, and `dispatch` is the *actual, unmodified*
    response object produced by that agent's own service layer — the
    orchestrator does not reshape or rename their fields. `notify` is the
    orchestrator's own summary (see `NotificationStatus`) rather than Agent
    4's raw response, because Agent 4 must be reachable even when
    notification delivery itself degrades or fails.
    """
    request_id: str
    triage: TriageAnalysis
    hospital: ScoredHospital
    dispatch: DispatchResponse
    notify: NotificationStatus
    timeline: Timeline
    generated_at: str
