"""
Data contracts for the Emergency Notification Agent (Agent 4).

Sits directly downstream of Agent 3 (Ambulance Dispatch) in the pipeline
described in the project brief, but — like Agents 1-3 — does NOT import
from any other agent's codebase. It agrees on a shared wire contract
instead: `NotifyRequest.hospital` / `.ambulance` are intentionally shaped
to accept Agent 1's selected hospital and Agent 3's dispatch result
almost as-is, so an orchestrator can pass them through with minimal
translation (see app/services/orchestrator.py for how Agents 1-3 are
already wired together the same way).

No dictionaries scattered through the code: every request/response shape
below is a proper Pydantic model.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EmergencyType(str, Enum):
    TRAUMA = "trauma"
    CARDIAC = "cardiac"
    STROKE = "stroke"
    RESPIRATORY = "respiratory"
    PEDIATRIC = "pediatric"
    OBSTETRIC = "obstetric"
    BURN = "burn"
    POISONING = "poisoning"
    GENERAL = "general"


class Urgency(str, Enum):
    CRITICAL = "critical"
    SERIOUS = "serious"
    MODERATE = "moderate"
    LOW = "low"


class Channel(str, Enum):
    SMS = "SMS"
    WHATSAPP = "WhatsApp"
    HOSPITAL_ALERT = "Hospital Alert"


class DeliveryStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    RETRYING = "retrying"


class HospitalInfo(BaseModel):
    """The receiving hospital. Same key fields as Agent 1's selected
    hospital / Agent 3's `DispatchRequest.hospital` — this agent only
    needs enough to name the destination in messages, not to re-score it."""
    hospital_id: str
    name: str
    address: str


class AmbulanceInfo(BaseModel):
    """The dispatched ambulance. Same key fields as Agent 3's
    `DispatchResponse` — this agent only needs enough to describe it in
    messages, not to re-select it."""
    ambulance_id: str
    driver_name: str
    eta_minutes: int = Field(..., ge=0, le=180)


class EmergencyContact(BaseModel):
    """A single person to notify. `phone` is validated for *shape* only
    (E.164-ish) at the model layer; whether it's deliverable is a
    delivery-layer concern handled gracefully by services/delivery.py —
    an invalid phone must degrade to a `failed` notification, never a
    500."""
    name: str = Field(..., min_length=1)
    relation: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=1)


class NotifyRequest(BaseModel):
    """What an orchestrator (or a direct caller) hands this agent once a
    hospital has been chosen and an ambulance dispatched."""
    patient_name: str = Field(..., min_length=1)
    emergency_type: EmergencyType
    urgency: Urgency
    hospital: HospitalInfo
    ambulance: AmbulanceInfo
    # Deliberately allowed to be empty: "no emergency contacts on file"
    # is a real, non-exceptional situation (see README "Error handling").
    # The hospital is still notified either way.
    emergency_contacts: list[EmergencyContact] = Field(default_factory=list)


class NotificationResult(BaseModel):
    """Delivery outcome for a single (recipient, channel) pair."""
    recipient: str
    channel: Channel
    status: DeliveryStatus
    attempts: int = Field(..., ge=1)
    reason: Optional[str] = None


class NotifySummary(BaseModel):
    contacts_notified: int
    hospital_notified: bool
    ambulance_eta: int


class NotifyResponse(BaseModel):
    """Result of a successful /api/v1/notify call. Every notification
    attempted is reported individually, plus a rolled-up summary."""
    request_id: str
    tracking_url: str
    notifications: list[NotificationResult]
    summary: NotifySummary
    generated_at: str


class NotificationLogEntry(BaseModel):
    """One durable log line, returned by the history lookup and used
    internally for auditability. See services/logger.py."""
    request_id: str
    recipient: str
    channel: Channel
    status: DeliveryStatus
    attempts: int
    timestamp: str
    message_preview: str


class NotificationHistoryResponse(BaseModel):
    request_id: str
    entries: list[NotificationLogEntry]
