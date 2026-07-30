from __future__ import annotations

from app.agents.notify.models import AmbulanceInfo, EmergencyType, HospitalInfo, Urgency
from app.agents.notify.services import message_builder

_HOSPITAL = HospitalInfo(hospital_id="HSP001", name="PSG Hospitals", address="Peelamedu, Coimbatore")
_AMBULANCE = AmbulanceInfo(ambulance_id="ALS-07", driver_name="Ravi Kumar", eta_minutes=6)
_TRACKING_URL = "https://swiftaid.live/track/ABC123"


def test_build_sms_contains_patient_name():
    text = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert "John Doe" in text


def test_build_sms_contains_eta():
    text = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert "6 minutes" in text


def test_build_sms_contains_hospital_name():
    text = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert "PSG Hospitals" in text


def test_build_sms_contains_tracking_url():
    text = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert _TRACKING_URL in text


def test_build_sms_mentions_cardiac_emergency():
    text = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert "cardiac" in text.lower()


def test_build_sms_is_deterministic():
    first = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    second = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert first == second


def test_build_whatsapp_contains_all_key_facts():
    text = message_builder.build_whatsapp("John Doe", EmergencyType.STROKE, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert "John Doe" in text
    assert "stroke" in text.lower()
    assert "PSG Hospitals" in text
    assert _HOSPITAL.address in text
    assert _TRACKING_URL in text


def test_build_whatsapp_differs_from_sms():
    sms = message_builder.build_sms("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    whatsapp = message_builder.build_whatsapp("John Doe", EmergencyType.CARDIAC, _HOSPITAL, _AMBULANCE, _TRACKING_URL)
    assert sms != whatsapp


def test_build_hospital_alert_contains_ambulance_details():
    text = message_builder.build_hospital_alert(
        "John Doe", EmergencyType.CARDIAC, Urgency.CRITICAL, _AMBULANCE, _HOSPITAL, _TRACKING_URL
    )
    assert "ALS-07" in text
    assert "Ravi Kumar" in text


def test_build_hospital_alert_contains_urgency():
    text = message_builder.build_hospital_alert(
        "John Doe", EmergencyType.CARDIAC, Urgency.CRITICAL, _AMBULANCE, _HOSPITAL, _TRACKING_URL
    )
    assert "critical" in text.lower()


def test_describe_emergency_type_covers_every_enum_member():
    for emergency_type in EmergencyType:
        description = message_builder.describe_emergency_type(emergency_type)
        assert isinstance(description, str)
        assert description
