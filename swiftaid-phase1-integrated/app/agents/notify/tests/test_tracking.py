from __future__ import annotations

from app.agents.notify.services import tracking


def test_tracking_id_is_deterministic_for_same_seed():
    first = tracking.generate_tracking_id("John Doe|HSP001|ALS-07|NTF-20260101-001")
    second = tracking.generate_tracking_id("John Doe|HSP001|ALS-07|NTF-20260101-001")
    assert first == second


def test_tracking_id_differs_for_different_seeds():
    first = tracking.generate_tracking_id("seed-one")
    second = tracking.generate_tracking_id("seed-two")
    assert first != second


def test_tracking_id_has_sa_prefix():
    tracking_id = tracking.generate_tracking_id("some-seed")
    assert tracking_id.startswith("SA-")
    assert tracking_id == tracking_id.upper()


def test_tracking_id_has_fixed_length():
    tracking_id = tracking.generate_tracking_id("a-completely-different-seed-value")
    assert len(tracking_id) == 8  # "SA-" + 5 digits
    assert tracking_id[3:].isdigit()


def test_build_tracking_url_format():
    url = tracking.build_tracking_url("SA-84931")
    assert url == "https://swiftaid.app/track/SA-84931"


def test_next_request_id_has_expected_prefix():
    tracking.reset_tracking()
    request_id = tracking.next_request_id()
    assert request_id.startswith("NTF-")


def test_next_request_id_increments():
    tracking.reset_tracking()
    first = tracking.next_request_id()
    second = tracking.next_request_id()
    assert first != second
    assert first.endswith("001")
    assert second.endswith("002")


def test_reset_tracking_restarts_the_counter():
    tracking.reset_tracking()
    tracking.next_request_id()
    tracking.next_request_id()
    tracking.reset_tracking()
    restarted = tracking.next_request_id()
    assert restarted.endswith("001")
