"""
Integration tests hitting the real FastAPI app end-to-end. Unlike Agent 1,
this agent has no external network dependency at all (the NLP layer is
pure Python), so every test here is expected to be fully deterministic.
"""
from fastapi.testclient import TestClient

from app.agents.triage.main import app

client = TestClient(app)


def test_health_check():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["service"] == "swiftaid-triage-chatbot"


def test_analyze_endpoint_happy_path():
    payload = {"message": "My father has severe chest pain, sweating, and pain in the left arm."}
    resp = client.post("/api/v1/triage/analyze", json=payload)
    assert resp.status_code == 200

    body = resp.json()
    analysis = body["analysis"]
    assert analysis["emergency_type"] == "cardiac"
    assert analysis["urgency"] in ("high", "critical")
    assert 0 <= analysis["confidence"] <= 1
    assert "chest_pain" in analysis["symptoms"]
    assert analysis["first_aid"]
    assert analysis["disclaimer"]
    assert analysis["hospital_intelligence_payload"]["emergency_type"] == "cardiac"


def test_analyze_endpoint_with_patient_location():
    payload = {
        "message": "My mother is unconscious.",
        "patient_location": {"latitude": 37.7749, "longitude": -122.4194},
    }
    resp = client.post("/api/v1/triage/analyze", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"]["urgency"] == "critical"
    assert body["analysis"]["hospital_intelligence_payload"]["location"]["latitude"] == 37.7749


def test_analyze_endpoint_rejects_empty_message():
    resp = client.post("/api/v1/triage/analyze", json={"message": ""})
    assert resp.status_code == 422  # pydantic min_length validation error


def test_analyze_endpoint_rejects_whitespace_only_message():
    resp = client.post("/api/v1/triage/analyze", json={"message": "   "})
    assert resp.status_code == 422  # pydantic field_validator rejects it


def test_analyze_endpoint_rejects_invalid_coordinates():
    payload = {
        "message": "My father has chest pain.",
        "patient_location": {"latitude": 999, "longitude": 0},
    }
    resp = client.post("/api/v1/triage/analyze", json=payload)
    assert resp.status_code == 422


def test_chat_endpoint_happy_path():
    payload = {"message": "My child has high fever.", "conversation_id": "conv-1"}
    resp = client.post("/api/v1/triage/chat", json=payload)
    assert resp.status_code == 200

    body = resp.json()
    assert body["conversation_id"] == "conv-1"
    assert "Possible emergency:" in body["reply"]
    assert "Recommended action:" in body["reply"]
    assert body["analysis"]["emergency_type"] in ("pediatric", "general_er")


def test_chat_endpoint_without_conversation_id_still_succeeds():
    resp = client.post("/api/v1/triage/chat", json={"message": "My brother met with an accident."})
    assert resp.status_code == 200
    assert resp.json()["conversation_id"] is None


def test_analyze_response_confidence_and_symptoms_types():
    resp = client.post("/api/v1/triage/analyze", json={"message": "unrelated small talk message"})
    assert resp.status_code == 200
    analysis = resp.json()["analysis"]
    assert isinstance(analysis["symptoms"], list)
    assert isinstance(analysis["confidence"], float)
    assert analysis["emergency_type"] == "general_er"
