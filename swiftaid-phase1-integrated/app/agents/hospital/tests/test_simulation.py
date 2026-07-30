from app.agents.hospital.models import EmergencyType
from app.agents.hospital.services.simulation import simulate_operational_state


def test_state_is_deterministic_per_hospital_id():
    a = simulate_operational_state("node/123", EmergencyType.TRAUMA)
    b = simulate_operational_state("node/123", EmergencyType.TRAUMA)
    assert a == b


def test_different_hospitals_can_differ():
    results = {
        simulate_operational_state(f"node/{i}", EmergencyType.TRAUMA).emergency_beds_available
        for i in range(20)
    }
    # Not every hospital should have identical bed counts.
    assert len(results) > 1


def test_general_er_specialty_always_present():
    state = simulate_operational_state("node/999", EmergencyType.GENERAL)
    assert "general_er" in state.specialties


def test_wait_time_bounded():
    for i in range(50):
        state = simulate_operational_state(f"node/{i}", EmergencyType.CARDIAC)
        assert 0 <= state.estimated_wait_minutes <= 120
