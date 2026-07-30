"""
Shared pytest fixtures.

This agent deliberately holds process-lifetime state (the request-ID
counter, the communication log) so it can actually "maintain notification
history" per the spec — which means tests that call /api/v1/notify must
not leak state into the next test. This autouse fixture resets both
stores before every test, the same way Agent 3's conftest.py resets its
fleet/tracking stores.
"""
from __future__ import annotations

import pytest

from app.agents.notify.services import logger as notify_logger
from app.agents.notify.services import tracking


@pytest.fixture(autouse=True)
def _reset_state():
    tracking.reset_tracking()
    notify_logger.reset_logs()
    yield
    tracking.reset_tracking()
    notify_logger.reset_logs()
