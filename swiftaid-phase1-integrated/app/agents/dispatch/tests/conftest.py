"""
Shared pytest fixtures.

Agent 1 and Agent 2 are fully stateless, so their tests need no isolation
fixtures. Agent 3 deliberately holds process-lifetime state (the fleet's
ambulance statuses, the dispatch tracking store) so it can actually
"track dispatch status" per the spec — which means tests that dispatch or
mutate the fleet must not leak state into the next test. This autouse
fixture resets both stores before every test, the same way a real service
would reset its database between test runs.
"""
from __future__ import annotations

import pytest

from app.agents.dispatch.services import fleet, tracking


@pytest.fixture(autouse=True)
def _reset_state():
    fleet.reset_fleet()
    tracking.reset_tracking()
    yield
    fleet.reset_fleet()
    tracking.reset_tracking()
