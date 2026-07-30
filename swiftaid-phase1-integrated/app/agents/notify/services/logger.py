"""
In-memory notification history / audit log.

Same rationale as Agent 3's `services/tracking.py`: "maintain notification
history" (per the spec) requires *something* to remember what was sent
after the API response has already gone out, and a real database is out
of scope for a stateless demo microservice. `reset_logs()` mirrors Agent
3's `reset_tracking()` for test isolation (see tests/conftest.py).

Deliberately separate from services/tracking.py (which only tracks
tracking-link/request IDs) so each module has one job: tracking.py hands
out IDs, logger.py remembers what happened.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.agents.notify.models import Channel, DeliveryStatus, NotificationLogEntry

_MESSAGE_PREVIEW_LENGTH = 60


class _LogStore:
    def __init__(self) -> None:
        self._entries: dict[str, list[NotificationLogEntry]] = {}

    def reset(self) -> None:
        self._entries = {}

    def append(self, entry: NotificationLogEntry) -> None:
        self._entries.setdefault(entry.request_id, []).append(entry)

    def get(self, request_id: str) -> list[NotificationLogEntry]:
        return list(self._entries.get(request_id, []))


_store = _LogStore()


def log_notification(
    request_id: str,
    recipient: str,
    channel: Channel,
    status: DeliveryStatus,
    attempts: int,
    message: str,
) -> NotificationLogEntry:
    entry = NotificationLogEntry(
        request_id=request_id,
        recipient=recipient,
        channel=channel,
        status=status,
        attempts=attempts,
        timestamp=datetime.now(timezone.utc).isoformat(),
        message_preview=message[:_MESSAGE_PREVIEW_LENGTH],
    )
    _store.append(entry)
    return entry


def get_history(request_id: str) -> list[NotificationLogEntry]:
    return _store.get(request_id)


def reset_logs() -> None:
    _store.reset()
