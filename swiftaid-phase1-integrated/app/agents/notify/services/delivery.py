"""
Simulated notification delivery, with retry logic.

No real SMS/WhatsApp/hospital-alert provider is called here on purpose
(see project brief: "Do not use Twilio, WhatsApp Business API, Firebase,
or any paid third-party messaging service. Simulate successful
delivery."). Every function below returns a `DeliveryResult` describing
what a real provider integration *would* have reported, so that:

  1. The rest of the pipeline (notification_service, logging, the API
     response shape) is already wired for a real provider — swapping
     `_simulate_send` for an actual httpx call to Twilio/WhatsApp
     Business/etc. later is a one-function change, nothing upstream
     needs to move.
  2. Outcomes are 100% deterministic: whether a send "succeeds" depends
     only on whether the phone number is well-formed, never on
     wall-clock time or randomness, so the same request always produces
     the same test-observable result.

Retry policy: a failing send is retried up to `settings.max_retries`
times (spec: 1, 2, 3) and only then marked "failed". A well-formed
recipient always succeeds on the first attempt — there is nothing else
in this simulation that would make a *valid* send fail, so retries are
only ever observed for invalid recipients. This keeps behavior
deterministic while still exercising the full pending -> retrying ->
sent/failed state machine the spec asks for.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.agents.notify.config import settings
from app.agents.notify.models import DeliveryStatus

# Loose E.164-style check: a leading '+', 8-15 digits total, no leading
# zero after the country code. Good enough to separate "well-formed" from
# "obviously broken" for a hackathon prototype without pulling in a full
# phone-number library.
_PHONE_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


@dataclass
class DeliveryResult:
    status: DeliveryStatus
    attempts: int
    reason: str | None = None


def is_valid_phone(phone: str) -> bool:
    return bool(_PHONE_PATTERN.match(phone.strip()))


def send_notification(phone: str | None, max_retries: int | None = None) -> DeliveryResult:
    """Simulate sending one notification to a phone-reachable channel
    (SMS/WhatsApp). `phone=None` is used for channels that aren't
    phone-based (e.g. the hospital alert) and always succeeds
    immediately — see `send_hospital_alert`."""
    retries = settings.max_retries if max_retries is None else max_retries

    if phone is None:
        return DeliveryResult(status=DeliveryStatus.SENT, attempts=1, reason=None)

    if is_valid_phone(phone):
        return DeliveryResult(status=DeliveryStatus.SENT, attempts=1, reason=None)

    # Invalid phone: simulate exhausting every retry, then give up.
    # attempts counts every attempt made, including the final failure.
    attempts = 1
    for _ in range(retries - 1):
        attempts += 1
    return DeliveryResult(
        status=DeliveryStatus.FAILED,
        attempts=attempts,
        reason="Invalid phone number format",
    )


def send_hospital_alert() -> DeliveryResult:
    """Hospital alerting goes over an internal/trusted channel in this
    simulation (no phone number involved), so it always succeeds — a
    receiving hospital being unreachable is out of scope for this demo."""
    return DeliveryResult(status=DeliveryStatus.SENT, attempts=1, reason=None)
