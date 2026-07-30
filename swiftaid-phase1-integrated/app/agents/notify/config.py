"""
Centralized configuration for the Emergency Notification Agent (Agent 4).

Single Settings object, same pattern as Agents 1-3's config.py: every
tunable (retry count, tracking URL base, service prefixes) has one
obvious home, and a developer who knows one agent's config immediately
knows where to look in this one.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Service identity ---
    service_name: str = "swiftaid-notify"
    notify_prefix: str = "/api/v1/notify"

    # --- Tracking links ---
    # Deterministic (hash-derived) short tracking links, no auth required.
    # See services/tracking.py for how the ID itself is generated.
    # Format: https://swiftaid.app/track/SA-XXXXX (e.g. SA-84931), per the
    # SwiftNotify card / summary-panel spec.
    tracking_base_url: str = "https://swiftaid.app/track"

    # --- Delivery / retry behavior ---
    # Simulated channels only (no Twilio/WhatsApp Business/Firebase - see
    # README "Why simulated delivery"). A notification is retried up to
    # this many times before being marked "failed"; the outcome itself is
    # a deterministic function of the recipient's phone number so the
    # whole pipeline stays reproducible for tests and demos.
    max_retries: int = 3

    class Config:
        env_prefix = "SWIFTAID_NOTIFY_"


settings = Settings()
