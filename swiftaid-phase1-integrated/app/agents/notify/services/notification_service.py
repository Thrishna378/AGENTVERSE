"""
Orchestrates Agent 4 (Emergency Notification): build every message,
attempt delivery to each emergency contact on every channel plus the
receiving hospital, generate a tracking link, log everything, and
assemble the response.

Mirrors the shape of Agent 3's `dispatch_engine.run_dispatch`: a single
orchestration function, request/response stamped at the top level,
everything underneath it a pure function apart from the two explicitly
stateful modules it touches (tracking, logger).

Never raises for "expected" bad inputs (invalid phone, no contacts) —
those degrade to `failed` / zero-notified results, per the spec's
"never crash the API." `NotifyProcessingError` exists only for the
top-level API layer's safety net, the same role Agent 3's
`NoAmbulanceAvailableError` plays.
"""
from __future__ import annotations

import logging

from datetime import datetime, timezone

from app.agents.notify.models import (
    Channel,
    EmergencyContact,
    NotificationResult,
    NotifyRequest,
    NotifyResponse,
    NotifySummary,
)
from app.agents.notify.services import delivery, logger as notify_logger, message_builder, tracking

logger = logging.getLogger(__name__)


class NotifyProcessingError(Exception):
    """Raised only for genuinely unexpected failures. Bad-but-foreseeable
    input (invalid phone, empty contact list) is handled gracefully and
    never reaches this."""


def _notify_contact(
    request_id: str,
    contact: EmergencyContact,
    request: NotifyRequest,
    tracking_url: str,
) -> list[NotificationResult]:
    """Send both channels (SMS + WhatsApp) to a single contact and log
    each attempt. Returns one NotificationResult per channel."""
    results: list[NotificationResult] = []

    sms_text = message_builder.build_sms(
        request.patient_name, request.emergency_type, request.hospital, request.ambulance, tracking_url
    )
    whatsapp_text = message_builder.build_whatsapp(
        request.patient_name, request.emergency_type, request.hospital, request.ambulance, tracking_url
    )

    for channel, message in ((Channel.SMS, sms_text), (Channel.WHATSAPP, whatsapp_text)):
        outcome = delivery.send_notification(contact.phone)
        notify_logger.log_notification(
            request_id=request_id,
            recipient=contact.relation,
            channel=channel,
            status=outcome.status,
            attempts=outcome.attempts,
            message=message,
        )
        results.append(
            NotificationResult(
                recipient=contact.relation,
                channel=channel,
                status=outcome.status,
                attempts=outcome.attempts,
                reason=outcome.reason,
            )
        )

    return results


def _notify_hospital(request_id: str, request: NotifyRequest, tracking_url: str) -> NotificationResult:
    message = message_builder.build_hospital_alert(
        request.patient_name,
        request.emergency_type,
        request.urgency,
        request.ambulance,
        request.hospital,
        tracking_url,
    )
    outcome = delivery.send_hospital_alert()
    notify_logger.log_notification(
        request_id=request_id,
        recipient="Hospital",
        channel=Channel.HOSPITAL_ALERT,
        status=outcome.status,
        attempts=outcome.attempts,
        message=message,
    )
    return NotificationResult(
        recipient="Hospital",
        channel=Channel.HOSPITAL_ALERT,
        status=outcome.status,
        attempts=outcome.attempts,
        reason=outcome.reason,
    )


async def run_notify(request: NotifyRequest) -> NotifyResponse:
    request_id = tracking.next_request_id()

    # Deterministic tracking ID: derived from stable request fields plus
    # the (also deterministic, monotonic) request_id, so repeated
    # requests with identical inputs still get distinct tracking links,
    # while a given request_id + payload combination always reproduces
    # the same link (useful for tests).
    seed = "|".join(
        [
            request.patient_name,
            request.hospital.hospital_id,
            request.ambulance.ambulance_id,
            request_id,
        ]
    )
    tracking_id = tracking.generate_tracking_id(seed)
    tracking_url = tracking.build_tracking_url(tracking_id)

    notifications: list[NotificationResult] = []
    contacts_notified = 0

    for contact in request.emergency_contacts:
        contact_results = _notify_contact(request_id, contact, request, tracking_url)
        notifications.extend(contact_results)
        if any(result.status.value == "sent" for result in contact_results):
            contacts_notified += 1

    hospital_result = _notify_hospital(request_id, request, tracking_url)
    notifications.append(hospital_result)

    return NotifyResponse(
        request_id=request_id,
        tracking_url=tracking_url,
        notifications=notifications,
        summary=NotifySummary(
            contacts_notified=contacts_notified,
            hospital_notified=hospital_result.status.value == "sent",
            ambulance_eta=request.ambulance.eta_minutes,
        ),
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


async def get_notification_history(request_id: str) -> list:
    return notify_logger.get_history(request_id)
