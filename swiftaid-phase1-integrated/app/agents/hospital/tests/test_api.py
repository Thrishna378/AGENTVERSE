"""
Integration test hitting the real FastAPI app. This environment has no
outbound network access, which is actually a perfect exercise of the
"OSM unreachable -> simulated fallback" reliability requirement from the
spec: every request here is expected to fall back gracefully rather than
error out.
"""
from fastapi.testclient import TestClient

from app.agents.hospital.main import app

client = TestClient(app)


def test_health_check():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_query_falls_back_gracefully_without_network():
    payload = {
        "location": {"latitude": 37.7749, "longitude": -122.4194},
        "emergency_type": "trauma",
        "severity": "critical",
        "patient_count": 1,
    }
    resp = client.post("/api/v1/hospital-intelligence/query", json=payload)
    assert resp.status_code == 200

    body = resp.json()
    assert body["ranked_hospitals"], "expected at least one ranked hospital"
    assert body["top_recommendation_id"] is not None
    assert "simulated" in body["data_source_summary"].lower()

    top = body["ranked_hospitals"][0]
    assert 0 <= top["recommendation_score"] <= 100
    assert 0 <= top["confidence_percent"] <= 100
    assert top["reasoning"]

    # Ranked descending by score
    scores = [h["recommendation_score"] for h in body["ranked_hospitals"]]
    assert scores == sorted(scores, reverse=True)


def test_query_rejects_invalid_coordinates():
    payload = {
        "location": {"latitude": 999, "longitude": 0},
        "emergency_type": "trauma",
    }
    resp = client.post("/api/v1/hospital-intelligence/query", json=payload)
    assert resp.status_code == 422  # pydantic validation error
