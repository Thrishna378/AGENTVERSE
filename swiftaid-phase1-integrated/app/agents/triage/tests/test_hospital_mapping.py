from app.agents.triage.models import EmergencyCategory, PatientLocation, UrgencyLevel
from app.agents.triage.services.hospital_mapping import build_hospital_intelligence_payload


def test_cardiac_critical_maps_correctly():
    payload = build_hospital_intelligence_payload(EmergencyCategory.CARDIAC, UrgencyLevel.CRITICAL, None)
    assert payload.emergency_type == "cardiac"
    assert payload.severity == "critical"
    assert payload.requires_icu is None


def test_unmapped_category_falls_back_to_general():
    payload = build_hospital_intelligence_payload(EmergencyCategory.NEUROLOGICAL, UrgencyLevel.HIGH, None)
    assert payload.emergency_type == "general"
    assert payload.severity == "serious"


def test_low_urgency_maps_to_moderate_severity():
    payload = build_hospital_intelligence_payload(EmergencyCategory.GENERAL_ER, UrgencyLevel.LOW, None)
    assert payload.severity == "moderate"


def test_location_is_passed_through_unchanged():
    location = PatientLocation(latitude=1.23, longitude=4.56)
    payload = build_hospital_intelligence_payload(EmergencyCategory.TRAUMA, UrgencyLevel.HIGH, location)
    assert payload.location.latitude == 1.23
    assert payload.location.longitude == 4.56


def test_every_emergency_category_has_a_mapping_result():
    for category in EmergencyCategory:
        payload = build_hospital_intelligence_payload(category, UrgencyLevel.MODERATE, None)
        assert payload.emergency_type  # never empty/None
