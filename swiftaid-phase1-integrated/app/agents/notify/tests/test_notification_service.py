from __future__ import annotations

import pytest

from app.agents.notify.models import (
    AmbulanceInfo,
    Channel,
    DeliveryStatus,
    EmergencyContact,
    EmergencyType,
    HospitalInfo,
    NotifyRequest,
    Urgency,
)
from app.agents.notify.services.notification_service import run_notify


def _request(**overrides) -> NotifyRequest:
    base = dict(
        patient_name="John Doe",
        emergency_type=EmergencyType.CARDIAC,
        urgency=Urgency.CRITICAL,
        hospital=HospitalInfo(hospital_id="HSP001", name="PSG Hospitals", address="Peelamedu, Coimbatore"),
        ambulance=AmbulanceInfo(ambulance_id="ALS-07", driver_name="Ravi Kumar", eta_minutes=6),
        emergency_contacts=[
            EmergencyContact(name="Priya", relation="Mother", phone="+919999999999"),
            EmergencyContact(name="Arun", relation="Brother", phone="+918888888888"),
        ],
    )
    base.update(overrides)
    return NotifyRequest(**base)


@pytest.mark.asyncio
async def test_run_notify_returns_request_id_and_tracking_url():
    response = await run_notify(_request())
    assert response.request_id.startswith("NTF-")
    assert response.tracking_url.startswith("https://swiftaid.app/track/")


@pytest.mark.asyncio
async def test_run_notify_sends_sms_and_whatsapp_per_contact():
    response = await run_notify(_request())
    contact_notifications = [n for n in response.notifications if n.channel in (Channel.SMS, Channel.WHATSAPP)]
    # 2 contacts x 2 channels
    assert len(contact_notifications) == 4


@pytest.mark.asyncio
async def test_run_notify_notifies_hospital():
    response = await run_notify(_request())
    hospital_notifications = [n for n in response.notifications if n.channel == Channel.HOSPITAL_ALERT]
    assert len(hospital_notifications) == 1
    assert hospital_notifications[0].status == DeliveryStatus.SENT
    assert response.summary.hospital_notified is True


@pytest.mark.asyncio
async def test_run_notify_summary_counts_contacts_notified():
    response = await run_notify(_request())
    assert response.summary.contacts_notified == 2


@pytest.mark.asyncio
async def test_run_notify_summary_reports_ambulance_eta():
    response = await run_notify(_request())
    assert response.summary.ambulance_eta == 6


@pytest.mark.asyncio
async def test_run_notify_with_empty_contacts_still_notifies_hospital():
    response = await run_notify(_request(emergency_contacts=[]))
    assert response.summary.contacts_notified == 0
    assert response.summary.hospital_notified is True
    channels = {n.channel for n in response.notifications}
    assert channels == {Channel.HOSPITAL_ALERT}


@pytest.mark.asyncio
async def test_run_notify_marks_invalid_phone_as_failed_but_does_not_raise():
    response = await run_notify(
        _request(emergency_contacts=[EmergencyContact(name="Priya", relation="Mother", phone="invalid-phone")])
    )
    contact_notifications = [n for n in response.notifications if n.channel != Channel.HOSPITAL_ALERT]
    assert all(n.status == DeliveryStatus.FAILED for n in contact_notifications)
    assert response.summary.contacts_notified == 0
    # Hospital notification is unaffected by a bad contact phone number.
    assert response.summary.hospital_notified is True


@pytest.mark.asyncio
async def test_run_notify_mixed_valid_and_invalid_contacts():
    response = await run_notify(
        _request(
            emergency_contacts=[
                EmergencyContact(name="Priya", relation="Mother", phone="+919999999999"),
                EmergencyContact(name="Arun", relation="Brother", phone="bad-number"),
            ]
        )
    )
    assert response.summary.contacts_notified == 1


@pytest.mark.asyncio
async def test_run_notify_request_ids_are_unique_across_calls():
    first = await run_notify(_request())
    second = await run_notify(_request())
    assert first.request_id != second.request_id


@pytest.mark.asyncio
async def test_run_notify_tracking_urls_differ_across_calls():
    first = await run_notify(_request())
    second = await run_notify(_request())
    assert first.tracking_url != second.tracking_url


@pytest.mark.asyncio
async def test_run_notify_failed_notification_includes_reason():
    response = await run_notify(
        _request(emergency_contacts=[EmergencyContact(name="Priya", relation="Mother", phone="not-a-phone")])
    )
    failed = [n for n in response.notifications if n.status == DeliveryStatus.FAILED]
    assert failed
    assert all(n.reason for n in failed)


@pytest.mark.asyncio
async def test_run_notify_generated_at_is_present():
    response = await run_notify(_request())
    assert response.generated_at
