"""
Integration tests hitting the real FastAPI app end-to-end. This agent has
no external network dependency (the fleet and scoring logic are pure
Python + in-memory state), so every test here is expected to be fully
deterministic — same spirit as Agent 2's test_api.py docstring.
"""
from fastapi.testclient import TestClient

from app.agents.dispatch.main import app

client = TestClient(app)

_VALID_PAYLOAD = {
    "hospital": {
        "hospital_id": "HSP102",
        "name": "City Medical Center",
        "latitude": 12.973,
        "longitude": 77.596,
    },
    "patient": {"latitude": 12.9716, "longitude": 77.5946},
    "emergency_type": "cardiac",
    "severity": "critical",
}


def test_health_check():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["service"] == "swiftaid-ambulance-dispatch"


def test_dispatch_request_happy_path():
    resp = client.post("/api/v1/dispatch/request", json=_VALID_PAYLOAD)
    assert resp.status_code == 200

    body = resp.json()
    assert body["dispatch_id"].startswith("DISP-")
    assert body["status"] == "DISPATCHED"
    assert body["priority"] == "Highest"
    assert body["eta_minutes"] >= 1
    assert body["selected_hospital"] == "City Medical Center"
    assert body["reasoning"]
    assert body["ambulance_id"]
    assert body["driver_name"]
    assert isinstance(body["equipment"], list)


def test_dispatch_then_status_lookup_round_trips():
    dispatch_resp = client.post("/api/v1/dispatch/request", json=_VALID_PAYLOAD)
    dispatch_id = dispatch_resp.json()["dispatch_id"]

    status_resp = client.get(f"/api/v1/dispatch/{dispatch_id}")
    assert status_resp.status_code == 200

    body = status_resp.json()
    assert body["dispatch_id"] == dispatch_id
    assert body["status"] == "DISPATCHED"
    assert body["ambulance_id"] == dispatch_resp.json()["ambulance_id"]


def test_dispatch_status_lookup_for_unknown_id_returns_404():
    resp = client.get("/api/v1/dispatch/DISP-DOES-NOT-EXIST")
    assert resp.status_code == 404


def test_fleet_status_endpoint():
    resp = client.get("/api/v1/fleet/status")
    assert resp.status_code == 200

    body = resp.json()
    assert body["total_ambulances"] > 0
    assert body["available_count"] >= 0
    assert len(body["ambulances"]) == body["total_ambulances"]
    for ambulance in body["ambulances"]:
        assert ambulance["status"] in ("Available", "En Route", "Busy", "Maintenance")


def test_dispatch_request_rejects_invalid_patient_coordinates():
    payload = {**_VALID_PAYLOAD, "patient": {"latitude": 999, "longitude": 0}}
    resp = client.post("/api/v1/dispatch/request", json=payload)
    assert resp.status_code == 422  # pydantic validation error


def test_dispatch_request_rejects_invalid_hospital_coordinates():
    payload = {
        **_VALID_PAYLOAD,
        "hospital": {"hospital_id": "HSP102", "name": "City Medical Center", "latitude": -999, "longitude": 77.596},
    }
    resp = client.post("/api/v1/dispatch/request", json=payload)
    assert resp.status_code == 422


def test_dispatch_request_rejects_missing_required_fields():
    resp = client.post("/api/v1/dispatch/request", json={"patient": {"latitude": 12.9, "longitude": 77.6}})
    assert resp.status_code == 422


def test_dispatch_request_rejects_invalid_emergency_type():
    payload = {**_VALID_PAYLOAD, "emergency_type": "not_a_real_type"}
    resp = client.post("/api/v1/dispatch/request", json=payload)
    assert resp.status_code == 422


def test_dispatch_request_defaults_severity_when_omitted():
    payload = {k: v for k, v in _VALID_PAYLOAD.items() if k != "severity"}
    resp = client.post("/api/v1/dispatch/request", json=payload)
    assert resp.status_code == 200
    assert resp.json()["priority"] == "High"  # default severity is "serious" -> High


def test_openapi_docs_available():
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    assert "/api/v1/dispatch/request" in resp.json()["paths"]
    assert "/api/v1/fleet/status" in resp.json()["paths"]
