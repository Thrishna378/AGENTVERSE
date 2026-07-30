from __future__ import annotations

from app.agents.notify.models import DeliveryStatus
from app.agents.notify.services import delivery


def test_valid_phone_is_recognized():
    assert delivery.is_valid_phone("+919999999999") is True


def test_missing_plus_prefix_is_invalid():
    assert delivery.is_valid_phone("919999999999") is False


def test_too_short_phone_is_invalid():
    assert delivery.is_valid_phone("+91999") is False


def test_non_numeric_phone_is_invalid():
    assert delivery.is_valid_phone("+91abcde9999") is False


def test_empty_phone_is_invalid():
    assert delivery.is_valid_phone("") is False


def test_send_notification_succeeds_for_valid_phone():
    result = delivery.send_notification("+919999999999")
    assert result.status == DeliveryStatus.SENT
    assert result.attempts == 1
    assert result.reason is None


def test_send_notification_fails_for_invalid_phone():
    result = delivery.send_notification("not-a-phone")
    assert result.status == DeliveryStatus.FAILED
    assert result.reason is not None


def test_send_notification_retries_before_failing():
    result = delivery.send_notification("not-a-phone", max_retries=3)
    assert result.attempts == 3


def test_send_notification_respects_custom_retry_count():
    result = delivery.send_notification("not-a-phone", max_retries=5)
    assert result.attempts == 5


def test_send_notification_is_deterministic():
    first = delivery.send_notification("+919999999999")
    second = delivery.send_notification("+919999999999")
    assert first.status == second.status
    assert first.attempts == second.attempts


def test_send_notification_never_raises_on_garbage_input():
    # Should degrade to a failed result, never throw.
    result = delivery.send_notification("!!!not a phone at all!!!")
    assert result.status == DeliveryStatus.FAILED


def test_send_notification_none_phone_always_succeeds():
    result = delivery.send_notification(None)
    assert result.status == DeliveryStatus.SENT
    assert result.attempts == 1


def test_send_hospital_alert_always_succeeds():
    result = delivery.send_hospital_alert()
    assert result.status == DeliveryStatus.SENT
    assert result.attempts == 1
    assert result.reason is None
