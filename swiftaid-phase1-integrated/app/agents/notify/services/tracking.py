"""
Tracking-link and request-ID generation.

Two different IDs are generated here, deliberately by two different
strategies:

- The *tracking ID* (in `https://swiftaid.app/track/SA-84931`) must be
  deterministic given the same emergency inputs — "random but repeatable
  for testing" per the spec — so it's derived from a hash of stable
  request fields. No network call, no auth, no external short-link
  service required for the hackathon prototype. Format is a fixed
  `SA-` prefix plus a 5-digit number (e.g. `SA-84931`), per the
  SwiftNotify card / summary-panel spec.
- The *request ID* (`NTF-YYYYMMDD-NNN`) identifies this particular
  notify call for logging/audit purposes, mirroring Agent 3's
  `DISP-YYYYMMDD-NNN` dispatch IDs. It increments per-process, so it is
  reset between tests the same way Agent 3's tracking store is (see
  tests/conftest.py).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from app.agents.notify.config import settings

_TRACKING_ID_PREFIX = "SA"
_TRACKING_ID_DIGITS = 5


def generate_tracking_id(seed: str) -> str:
    """Deterministic short ID: same seed always yields the same ID, and
    different seeds yield (effectively) different IDs, without needing
    any stored state. Fixed `SA-` prefix + 5 digits (e.g. `SA-84931`),
    URL-safe."""
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    numeric = int(digest, 16) % (10 ** _TRACKING_ID_DIGITS)
    return f"{_TRACKING_ID_PREFIX}-{numeric:0{_TRACKING_ID_DIGITS}d}"


def build_tracking_url(tracking_id: str) -> str:
    return f"{settings.tracking_base_url}/{tracking_id}"


class _RequestIdCounter:
    """Process-lifetime counter for human-readable request IDs. Same
    reset-for-tests pattern as Agent 3's `_TrackingStore`."""

    def __init__(self) -> None:
        self._counter: int = 0
        self._counter_date: str | None = None

    def reset(self) -> None:
        self._counter = 0
        self._counter_date = None

    def next_id(self) -> str:
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        if today != self._counter_date:
            self._counter_date = today
            self._counter = 0
        self._counter += 1
        return f"NTF-{today}-{self._counter:03d}"


_counter = _RequestIdCounter()


def next_request_id() -> str:
    return _counter.next_id()


def reset_tracking() -> None:
    _counter.reset()
