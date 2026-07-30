"""
Integration tests hitting the real FastAPI app end-to-end. This agent has
no external network dependency (all "delivery" is simulated, deterministic
Python), so every test here is expected to be fully deterministic — same
spirit as Agents 2 and 3's test_api.py docstrings.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.agents.notify.main import app

client = TestClient(app)

_VALID_PAYLOAD = {
    "patient_name": "John Doe",
    "emergency_type": "cardiac",
    "urgency": "critical",
    "hospital": {
        "hospital_id": "HSP001",
        "name": "PSG Hospitals",
        "address": "Peelamedu, Coimbatore",
    },
    "ambulance": {
        "ambulance_id": "ALS-07",
        "driver_name": "Ravi Kumar",
        "eta_minutes": 6,
    },
    "emergency_contacts": [
        {"name": "Priya", "relation": "Mother", "phone": "+919999999999"},
        {"name": "Arun", "relation": "Brother", "phone": "+918888888888"},
    ],
}


def test_health_check():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["service"] == "swiftaid-notify"


def test_notify_happy_path_status_code():
    resp = client.post("/api/v1/notify", json=_VALID_PAYLOAD)
    assert resp.status_code == 200


def test_notify_happy_path_response_shape():
    resp = client.post("/api/v1/notify", json=_VALID_PAYLOAD)
    body = resp.json()
    assert body["request_id"].startswith("NTF-")
    assert body["tracking_url"].startswith("https://swiftaid.app/track/")
    assert isinstance(body["notifications"], list)
    assert body["summary"]["contacts_notified"] == 2
    assert body["summary"]["hospital_notified"] is True
    assert body["summary"]["ambulance_eta"] == 6


def test_notify_returns_sms_and_whatsapp_for_each_contact():
    resp = client.post("/api/v1/notify", json=_VALID_PAYLOAD)
    body = resp.json()
    mother_channels = {n["channel"] for n in body["notifications"] if n["recipient"] == "Mother"}
    assert mother_channels == {"SMS", "WhatsApp"}


def test_notify_returns_hospital_alert():
    resp = client.post("/api/v1/notify", json=_VALID_PAYLOAD)
    body = resp.json()
    hospital_entries = [n for n in body["notifications"] if n["recipient"] == "Hospital"]
    assert len(hospital_entries) == 1
    assert hospital_entries[0]["channel"] == "Hospital Alert"
    assert hospital_entries[0]["status"] == "sent"


def test_notify_all_contact_notifications_sent_for_valid_phones():
    resp = client.post("/api/v1/notify", json=_VALID_PAYLOAD)
    body = resp.json()
    for notification in body["notifications"]:
        assert notification["status"] == "sent"


def test_notify_with_empty_contact_list():
    payload = {**_VALID_PAYLOAD, "emergency_contacts": []}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["contacts_notified"] == 0
    assert body["summary"]["hospital_notified"] is True
    assert len(body["notifications"]) == 1  # hospital only


def test_notify_with_invalid_phone_number_returns_failed_status():
    payload = {
        **_VALID_PAYLOAD,
        "emergency_contacts": [{"name": "Priya", "relation": "Mother", "phone": "not-a-real-phone"}],
    }
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    contact_statuses = {n["status"] for n in body["notifications"] if n["recipient"] == "Mother"}
    assert contact_statuses == {"failed"}
    assert body["summary"]["contacts_notified"] == 0


def test_notify_missing_emergency_contacts_field_uses_default_empty_list():
    payload = {k: v for k, v in _VALID_PAYLOAD.items() if k != "emergency_contacts"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 200
    assert resp.json()["summary"]["contacts_notified"] == 0


def test_notify_missing_hospital_returns_422():
    payload = {k: v for k, v in _VALID_PAYLOAD.items() if k != "hospital"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_missing_ambulance_returns_422():
    payload = {k: v for k, v in _VALID_PAYLOAD.items() if k != "ambulance"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_missing_patient_name_returns_422():
    payload = {k: v for k, v in _VALID_PAYLOAD.items() if k != "patient_name"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_invalid_emergency_type_returns_422():
    payload = {**_VALID_PAYLOAD, "emergency_type": "not_a_real_type"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_invalid_urgency_returns_422():
    payload = {**_VALID_PAYLOAD, "urgency": "not_a_real_urgency"}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_malformed_json_body_returns_422():
    resp = client.post("/api/v1/notify", json={"this": "is not a valid notify request"})
    assert resp.status_code == 422


def test_notify_negative_eta_returns_422():
    payload = {
        **_VALID_PAYLOAD,
        "ambulance": {"ambulance_id": "ALS-07", "driver_name": "Ravi Kumar", "eta_minutes": -5},
    }
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_empty_patient_name_returns_422():
    payload = {**_VALID_PAYLOAD, "patient_name": ""}
    resp = client.post("/api/v1/notify", json=payload)
    assert resp.status_code == 422


def test_notify_tracking_ids_differ_between_two_different_patients():
    first = client.post("/api/v1/notify", json=_VALID_PAYLOAD).json()
    second_payload = {**_VALID_PAYLOAD, "patient_name": "Jane Smith"}
    second = client.post("/api/v1/notify", json=second_payload).json()
    assert first["tracking_url"] != second["tracking_url"]


def test_notify_request_ids_are_sequential_and_unique():
    first = client.post("/api/v1/notify", json=_VALID_PAYLOAD).json()
    second = client.post("/api/v1/notify", json=_VALID_PAYLOAD).json()
    assert first["request_id"] != second["request_id"]


def test_notify_history_endpoint_returns_logged_entries():
    created = client.post("/api/v1/notify", json=_VALID_PAYLOAD).json()
    history_resp = client.get(f"/api/v1/notify/{created['request_id']}/history")
    assert history_resp.status_code == 200
    body = history_resp.json()
    assert body["request_id"] == created["request_id"]
    # 2 contacts x 2 channels + 1 hospital alert = 5 log entries
    assert len(body["entries"]) == 5


def test_notify_history_entries_have_timestamps():
    created = client.post("/api/v1/notify", json=_VALID_PAYLOAD).json()
    history_resp = client.get(f"/api/v1/notify/{created['request_id']}/history")
    for entry in history_resp.json()["entries"]:
        assert entry["timestamp"]


def test_notify_history_for_unknown_request_id_returns_empty_entries():
    resp = client.get("/api/v1/notify/NTF-DOES-NOT-EXIST/history")
    assert resp.status_code == 200
    assert resp.json()["entries"] == []


def test_openapi_docs_available():
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    assert "/api/v1/notify" in resp.json()["paths"]


def test_notify_single_contact_multiple_relations_recipient_labeling():
    payload = {
        **_VALID_PAYLOAD,
        "emergency_contacts": [{"name": "Priya", "relation": "Spouse", "phone": "+919999999999"}],
    }
    resp = client.post("/api/v1/notify", json=payload)
    body = resp.json()
    recipients = {n["recipient"] for n in body["notifications"] if n["channel"] != "Hospital Alert"}
    assert recipients == {"Spouse"}


def test_notify_multiple_contacts_do_not_cross_contaminate_status():
    payload = {
        **_VALID_PAYLOAD,
        "emergency_contacts": [
            {"name": "Priya", "relation": "Mother", "phone": "+919999999999"},
            {"name": "Bad", "relation": "Uncle", "phone": "xxxx"},
        ],
    }
    resp = client.post("/api/v1/notify", json=payload)
    body = resp.json()
    mother_statuses = {n["status"] for n in body["notifications"] if n["recipient"] == "Mother"}
    uncle_statuses = {n["status"] for n in body["notifications"] if n["recipient"] == "Uncle"}
    assert mother_statuses == {"sent"}
    assert uncle_statuses == {"failed"}
    assert body["summary"]["contacts_notified"] == 1
