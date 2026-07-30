"""
Dispatch ID generation and in-memory dispatch status tracking.

Like fleet.py, this module holds process-lifetime state on purpose:
"track dispatch status" (per the spec) requires *something* to remember a
dispatch after the initial response is returned, and a database is out of
scope for a stateless demo microservice. `reset_tracking()` mirrors
`reset_fleet()` for test isolation (see tests/conftest.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.agents.dispatch.models import DispatchStatus, Priority


@dataclass
class DispatchRecord:
    dispatch_id: str
    ambulance_id: str
    driver_name: str
    status: DispatchStatus
    priority: Priority
    eta_minutes: int
    selected_hospital: str
    reasoning: str
    created_at: str


class _TrackingStore:
    def __init__(self) -> None:
        self._records: dict[str, DispatchRecord] = {}
        self._counter: int = 0
        self._counter_date: str | None = None

    def reset(self) -> None:
        self._records = {}
        self._counter = 0
        self._counter_date = None

    def next_dispatch_id(self) -> str:
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        if today != self._counter_date:
            self._counter_date = today
            self._counter = 0
        self._counter += 1
        return f"DISP-{today}-{self._counter:03d}"

    def save(self, record: DispatchRecord) -> None:
        self._records[record.dispatch_id] = record

    def get(self, dispatch_id: str) -> DispatchRecord | None:
        return self._records.get(dispatch_id)


_store = _TrackingStore()


def next_dispatch_id() -> str:
    return _store.next_dispatch_id()


def save_dispatch(record: DispatchRecord) -> None:
    _store.save(record)


def get_dispatch(dispatch_id: str) -> DispatchRecord | None:
    return _store.get(dispatch_id)


def reset_tracking() -> None:
    _store.reset()
