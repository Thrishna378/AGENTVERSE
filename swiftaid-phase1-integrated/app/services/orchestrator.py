"""
SwiftAid orchestrator: wires the four independent agents together for the
master `/api/v1/emergency` endpoint.

This is the ONLY layer that is allowed to know about all four agents.
Each agent was deliberately built to avoid importing the others (see the
docstrings in their own models.py files) and instead agrees on a shared
wire contract — matching field names and enum *values* across
`PatientLocation`, `EmergencyType`/`EmergencyCategory`, and `Severity`.
This module is exactly the "whatever orchestrates the two agents" piece
that Agent 2's `hospital_mapping.py` docstring anticipates.

No agent logic is modified here — this module only translates data between
the four already-working services and calls their existing entry points:
    - app.agents.triage.services.triage_engine.run_analyze
    - app.agents.hospital.services.hospital_intelligence.run_hospital_intelligence
    - app.agents.dispatch.services.dispatch_engine.run_dispatch
    - app.agents.notify.services.notification_service.run_notify

Step 4 (SwiftNotify) is deliberately isolated from steps 1-3: it never
raises `OrchestrationError` and can never turn an otherwise-successful
triage/hospital/dispatch result into a failed HTTP response. A patient
whose ambulance was successfully dispatched must always get that result
back, even if notifying family/hospital degrades or fails outright — see
`_run_notification_step`.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from app.agents.dispatch.models import (
    DispatchRequest,
    DispatchResponse,
    EmergencyType as DispatchEmergencyType,
    HospitalRef,
    PatientLocation as DispatchPatientLocation,
    Severity as DispatchSeverity,
)
from app.agents.dispatch.services.dispatch_engine import NoAmbulanceAvailableError, run_dispatch
from app.agents.hospital.models import (
    EmergencyType as HospitalEmergencyType,
    HospitalIntelligenceRequest,
    PatientLocation as HospitalPatientLocation,
    ScoredHospital,
    Severity as HospitalSeverity,
)
from app.agents.hospital.services.hospital_intelligence import run_hospital_intelligence
from app.agents.hospital.services.osm_client import OSMUnavailableError
from app.agents.notify.models import (
    AmbulanceInfo as NotifyAmbulanceInfo,
    EmergencyContact as NotifyEmergencyContact,
    EmergencyType as NotifyEmergencyType,
    HospitalInfo as NotifyHospitalInfo,
    NotifyRequest,
    NotifyResponse,
    Urgency as NotifyUrgency,
)
from app.agents.notify.services.notification_service import NotifyProcessingError, run_notify
from app.agents.triage.models import (
    PatientLocation as TriagePatientLocation,
    TriageAnalyzeRequest,
)
from app.agents.triage.services.triage_engine import TriageProcessingError, run_analyze
from app.models.emergency import (
    EmergencyRequest,
    EmergencyResponse,
    NotificationStatus,
    Timeline,
)

logger = logging.getLogger(__name__)

_FALLBACK_PATIENT_NAME = "Patient"


class OrchestrationError(Exception):
    """Raised when the pipeline cannot proceed (bad input, no data, etc.)."""


def _first_aid_summary(first_aid_steps: list[str]) -> str:
    if not first_aid_steps:
        return "Follow standard emergency precautions and stay with the patient until help arrives."
    return " ".join(first_aid_steps)


def _hospital_summary(top_hospital) -> str:
    return (
        f"{top_hospital.name} selected — {top_hospital.distance_km:.1f} km away, "
        f"est. wait {top_hospital.estimated_wait_minutes} min "
        f"(confidence {top_hospital.confidence_percent:.0f}%)."
    )


def _hospital_address(top_hospital: ScoredHospital) -> str:
    """SwiftNotify's `HospitalInfo.address` is a required field, but Agent
    1's `ScoredHospital.address` is `Optional[str]` (simulated-fallback
    hospitals sometimes have none — see app/agents/hospital/models.py).
    Passing `None` straight through would raise an unhandled Pydantic
    ValidationError deep in the pipeline, which the router's top-level
    `except Exception` would turn into a generic 500 — exactly the
    "backend sometimes throws generic internal errors" symptom. Fixing the
    root cause here means SwiftNotify never receives an empty/missing
    address field in the first place."""
    if top_hospital.address:
        return top_hospital.address
    return f"Near {top_hospital.latitude:.4f}, {top_hospital.longitude:.4f} (address unavailable)"


def _build_notify_request(
    request: EmergencyRequest,
    payload_severity: str,
    payload_emergency_type: str,
    top_hospital: ScoredHospital,
    dispatch_response: DispatchResponse,
) -> NotifyRequest:
    """
    Translates the pipeline's own data (triage payload + Agent 1's selected
    hospital + Agent 3's dispatch result + whatever the caller supplied
    about the patient/contacts) into SwiftNotify's `NotifyRequest`.

    This is the fix for "SwiftNotify receives missing or empty data":
    every field SwiftNotify requires is given a real, well-formed value
    here, with an explicit fallback for the two the rest of the pipeline
    doesn't otherwise produce (`patient_name`, `emergency_contacts`) rather
    than leaving them missing.
    """
    patient_name = (request.patient_name or "").strip() or _FALLBACK_PATIENT_NAME

    contacts = [
        NotifyEmergencyContact(name=c.name, relation=c.relation, phone=c.phone)
        for c in request.emergency_contacts
    ]

    return NotifyRequest(
        patient_name=patient_name,
        emergency_type=NotifyEmergencyType(payload_emergency_type),
        # `payload_severity` is one of Agent 1's Severity values
        # (critical/serious/moderate — see hospital/models.py), which is
        # exactly a subset of SwiftNotify's Urgency values, so this is a
        # direct, lossless mapping, not a guess.
        urgency=NotifyUrgency(payload_severity),
        hospital=NotifyHospitalInfo(
            hospital_id=top_hospital.osm_id,
            name=top_hospital.name,
            address=_hospital_address(top_hospital),
        ),
        ambulance=NotifyAmbulanceInfo(
            ambulance_id=dispatch_response.ambulance_id,
            driver_name=dispatch_response.driver_name,
            eta_minutes=dispatch_response.eta_minutes,
        ),
        emergency_contacts=contacts,
    )


def _summarize_notification(
    notify_response: NotifyResponse, contact_count: int
) -> tuple[str, str, str]:
    """Turns SwiftNotify's per-notification results into the three
    human-readable strings the Emergency Summary panel shows: an overall
    status line, a family status, and a hospital status. Replaces a single
    generic "notified" boolean with the specific, meaningful messages the
    brief asks for (e.g. "Hospital unavailable." / "Family notification
    completed successfully.") instead of a one-size-fits-all string."""
    hospital_sent = notify_response.summary.hospital_notified
    hospital_status = "Sent" if hospital_sent else "Failed"

    if contact_count == 0:
        family_status = "No emergency contacts on file"
    else:
        contacts_notified = notify_response.summary.contacts_notified
        if contacts_notified == contact_count:
            family_status = "Sent"
        elif contacts_notified == 0:
            family_status = "Failed"
        else:
            family_status = f"Partially sent ({contacts_notified}/{contact_count})"

    if hospital_sent and family_status in ("Sent", "No emergency contacts on file"):
        status = "Notifications completed successfully."
    elif not hospital_sent and family_status == "Failed":
        status = "Hospital unavailable. Family notification failed."
    elif not hospital_sent:
        status = "Hospital unavailable. Family notification completed successfully."
    else:
        status = "Hospital notified. Family notification failed."

    return status, family_status, hospital_status


async def _run_notification_step(
    request: EmergencyRequest,
    payload_severity: str,
    payload_emergency_type: str,
    top_hospital: ScoredHospital,
    dispatch_response: DispatchResponse,
) -> NotificationStatus:
    """
    Step 4: Agent 4 — Emergency Notification.

    Deliberately never raises `OrchestrationError` — per the brief, a
    notification problem must never crash the endpoint or hide an
    otherwise-successful triage/hospital/dispatch result. Any failure here
    (a malformed field, an unexpected exception inside SwiftNotify) instead
    degrades to a `NotificationStatus` with a descriptive `status` message
    ending in "Notification Failed", which the frontend can render exactly
    like any other status.
    """
    now = datetime.now(timezone.utc).isoformat()
    try:
        notify_request = _build_notify_request(
            request, payload_severity, payload_emergency_type, top_hospital, dispatch_response
        )
    except (ValueError, TypeError) as exc:
        # A payload/severity value that doesn't map onto SwiftNotify's
        # vocabulary, or a malformed contact — a descriptive, contained
        # failure rather than an unhandled 500.
        logger.warning("Could not build a notification request: %s", exc)
        return NotificationStatus(
            status="Notification Failed",
            family_status="Failed",
            hospital_status="Failed",
            tracking_id=None,
            tracking_url=None,
            last_updated=now,
        )

    try:
        notify_response = await run_notify(notify_request)
    except NotifyProcessingError as exc:
        logger.warning("SwiftNotify rejected the notification request: %s", exc)
        return NotificationStatus(
            status="Notification Failed",
            family_status="Failed",
            hospital_status="Failed",
            tracking_id=None,
            tracking_url=None,
            last_updated=now,
        )
    except Exception:  # noqa: BLE001 — never let a notification bug fail the emergency response
        logger.exception("Unexpected error while sending emergency notifications")
        return NotificationStatus(
            status="Notification Failed",
            family_status="Failed",
            hospital_status="Failed",
            tracking_id=None,
            tracking_url=None,
            last_updated=now,
        )

    status, family_status, hospital_status = _summarize_notification(
        notify_response, len(request.emergency_contacts)
    )
    tracking_id = notify_response.tracking_url.rstrip("/").rsplit("/", 1)[-1]

    return NotificationStatus(
        status=status,
        family_status=family_status,
        hospital_status=hospital_status,
        tracking_id=tracking_id,
        tracking_url=notify_response.tracking_url,
        last_updated=notify_response.generated_at,
    )


async def run_emergency_pipeline(request: EmergencyRequest) -> EmergencyResponse:
    """
    Runs the full SwiftAid pipeline for a single incoming emergency:

        Patient message -> Agent 2 (Triage) -> Agent 1 (Hospital Intelligence)
        -> Agent 3 (Ambulance Dispatch) -> Agent 4 (Notification)
        -> combined response.
    """
    request_id = str(uuid.uuid4())

    # ------------------------------------------------------------------
    # Step 1: Agent 2 — AI Triage Chatbot
    # ------------------------------------------------------------------
    triage_location = None
    if request.patient_location is not None:
        triage_location = TriagePatientLocation(
            latitude=request.patient_location.latitude,
            longitude=request.patient_location.longitude,
        )

    try:
        triage_response = await run_analyze(
            TriageAnalyzeRequest(message=request.message, patient_location=triage_location)
        )
    except TriageProcessingError as exc:
        raise OrchestrationError(f"Triage step failed: {exc}") from exc

    analysis = triage_response.analysis
    payload = analysis.hospital_intelligence_payload

    # ------------------------------------------------------------------
    # Step 2: Agent 1 — Hospital Intelligence
    # ------------------------------------------------------------------
    if payload.location is not None:
        hospital_location = HospitalPatientLocation(
            latitude=payload.location.latitude,
            longitude=payload.location.longitude,
        )
    elif request.patient_location is not None:
        hospital_location = HospitalPatientLocation(
            latitude=request.patient_location.latitude,
            longitude=request.patient_location.longitude,
        )
    else:
        raise OrchestrationError(
            "patient_location is required to run hospital intelligence "
            "(none was supplied in the request or produced by triage)"
        )

    hospital_request = HospitalIntelligenceRequest(
        location=hospital_location,
        emergency_type=HospitalEmergencyType(payload.emergency_type),
        severity=HospitalSeverity(payload.severity),
        requires_icu=payload.requires_icu,
    )

    logger.info(
        "[LOC-TRACE][orchestrator->SwiftMatch] request_id=%s lat=%s lon=%s source=%s",
        request_id,
        hospital_location.latitude,
        hospital_location.longitude,
        "triage_payload" if payload.location is not None else "request.patient_location",
    )

    try:
        hospital_response = await run_hospital_intelligence(hospital_request)
    except OSMUnavailableError as exc:
        raise OrchestrationError(f"Hospital intelligence step failed: {exc}") from exc

    if not hospital_response.ranked_hospitals:
        raise OrchestrationError("Hospital intelligence returned no candidate hospitals")

    top_hospital = hospital_response.ranked_hospitals[0]
    logger.info(
        "[LOC-TRACE][SwiftMatch result] request_id=%s data_source_summary=%r top_hospital=%r "
        "top_hospital_data_source=%r",
        request_id,
        hospital_response.data_source_summary,
        top_hospital.name,
        top_hospital.data_source,
    )

    # ------------------------------------------------------------------
    # Step 3: Agent 3 — Ambulance Dispatch
    # ------------------------------------------------------------------
    dispatch_request = DispatchRequest(
        hospital=HospitalRef(
            hospital_id=top_hospital.osm_id,
            name=top_hospital.name,
            latitude=top_hospital.latitude,
            longitude=top_hospital.longitude,
        ),
        patient=DispatchPatientLocation(
            latitude=hospital_location.latitude,
            longitude=hospital_location.longitude,
        ),
        emergency_type=DispatchEmergencyType(payload.emergency_type),
        severity=DispatchSeverity(payload.severity),
    )

    try:
        dispatch_response = await run_dispatch(dispatch_request)
    except NoAmbulanceAvailableError as exc:
        raise OrchestrationError(f"Dispatch step failed: {exc}") from exc

    # ------------------------------------------------------------------
    # Step 4: Agent 4 — Emergency Notification (SwiftNotify)
    # ------------------------------------------------------------------
    notify_status = await _run_notification_step(
        request=request,
        payload_severity=payload.severity,
        payload_emergency_type=payload.emergency_type,
        top_hospital=top_hospital,
        dispatch_response=dispatch_response,
    )

    # ------------------------------------------------------------------
    # Assemble combined response
    # ------------------------------------------------------------------
    timeline = Timeline(
        first_aid=_first_aid_summary(analysis.first_aid),
        hospital=_hospital_summary(top_hospital),
        ambulance_eta=f"{dispatch_response.eta_minutes} minutes",
        notify=notify_status.status,
    )

    return EmergencyResponse(
        request_id=request_id,
        triage=analysis,
        hospital=top_hospital,
        dispatch=dispatch_response,
        notify=notify_status,
        timeline=timeline,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
