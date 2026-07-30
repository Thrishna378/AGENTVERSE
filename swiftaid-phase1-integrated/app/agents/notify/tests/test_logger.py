from __future__ import annotations

from app.agents.notify.models import Channel, DeliveryStatus
from app.agents.notify.services import logger as notify_logger


def test_log_notification_returns_entry_with_expected_fields():
    entry = notify_logger.log_notification(
        request_id="NTF-TEST-001",
        recipient="Mother",
        channel=Channel.SMS,
        status=DeliveryStatus.SENT,
        attempts=1,
        message="hello world",
    )
    assert entry.request_id == "NTF-TEST-001"
    assert entry.recipient == "Mother"
    assert entry.channel == Channel.SMS
    assert entry.status == DeliveryStatus.SENT
    assert entry.attempts == 1
    assert entry.timestamp


def test_log_notification_truncates_long_messages():
    long_message = "x" * 500
    entry = notify_logger.log_notification(
        request_id="NTF-TEST-002",
        recipient="Mother",
        channel=Channel.SMS,
        status=DeliveryStatus.SENT,
        attempts=1,
        message=long_message,
    )
    assert len(entry.message_preview) <= 60


def test_get_history_returns_entries_in_order():
    notify_logger.log_notification(
        request_id="NTF-TEST-003", recipient="Mother", channel=Channel.SMS,
        status=DeliveryStatus.SENT, attempts=1, message="first",
    )
    notify_logger.log_notification(
        request_id="NTF-TEST-003", recipient="Mother", channel=Channel.WHATSAPP,
        status=DeliveryStatus.SENT, attempts=1, message="second",
    )
    history = notify_logger.get_history("NTF-TEST-003")
    assert len(history) == 2
    assert history[0].channel == Channel.SMS
    assert history[1].channel == Channel.WHATSAPP


def test_get_history_for_unknown_request_id_returns_empty_list():
    assert notify_logger.get_history("NTF-DOES-NOT-EXIST") == []


def test_reset_logs_clears_all_history():
    notify_logger.log_notification(
        request_id="NTF-TEST-004", recipient="Mother", channel=Channel.SMS,
        status=DeliveryStatus.SENT, attempts=1, message="hi",
    )
    notify_logger.reset_logs()
    assert notify_logger.get_history("NTF-TEST-004") == []
