import math

from app.agents.dispatch.config import settings
from app.agents.dispatch.services.eta import estimate_eta_minutes


def test_zero_distance_returns_turnout_time_only():
    eta = estimate_eta_minutes(0.0)
    assert eta == max(1, math.ceil(settings.dispatch_turnout_minutes))


def test_eta_increases_with_distance():
    near = estimate_eta_minutes(2.0)
    far = estimate_eta_minutes(20.0)
    assert far > near


def test_eta_is_always_at_least_one_minute():
    assert estimate_eta_minutes(0.0) >= 1
    assert estimate_eta_minutes(0.001) >= 1


def test_eta_matches_expected_formula():
    distance_km = 10.0
    expected = math.ceil(
        settings.dispatch_turnout_minutes + (distance_km / settings.average_traffic_speed_kmph) * 60
    )
    assert estimate_eta_minutes(distance_km) == expected


def test_eta_is_an_integer_number_of_minutes():
    eta = estimate_eta_minutes(7.3)
    assert isinstance(eta, int)
