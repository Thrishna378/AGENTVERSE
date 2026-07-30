from app.agents.dispatch.models import AmbulanceStatus
from app.agents.dispatch.services import fleet


def test_fleet_is_deterministic_across_resets():
    before = fleet.get_all_ambulances()
    fleet.reset_fleet()
    after = fleet.get_all_ambulances()

    before_ids = sorted(a.ambulance_id for a in before)
    after_ids = sorted(a.ambulance_id for a in after)
    assert before_ids == after_ids

    before_map = {a.ambulance_id: a for a in before}
    after_map = {a.ambulance_id: a for a in after}
    for ambulance_id in before_map:
        assert before_map[ambulance_id].latitude == after_map[ambulance_id].latitude
        assert before_map[ambulance_id].longitude == after_map[ambulance_id].longitude
        assert before_map[ambulance_id].vehicle_type == after_map[ambulance_id].vehicle_type
        assert before_map[ambulance_id].equipment == after_map[ambulance_id].equipment


def test_fleet_has_at_least_one_ambulance_of_each_status():
    statuses = {a.status for a in fleet.get_all_ambulances()}
    assert AmbulanceStatus.AVAILABLE in statuses
    assert AmbulanceStatus.BUSY in statuses or AmbulanceStatus.EN_ROUTE in statuses
    assert AmbulanceStatus.MAINTENANCE in statuses


def test_available_ambulances_excludes_busy_en_route_and_maintenance():
    available = fleet.get_available_ambulances()
    assert available, "expected at least one available ambulance"
    for ambulance in available:
        assert ambulance.status == AmbulanceStatus.AVAILABLE


def test_assign_ambulance_marks_it_en_route_and_unavailable():
    available_before = fleet.get_available_ambulances()
    target = available_before[0]

    fleet.assign_ambulance(target.ambulance_id, "DISP-TEST-001")

    updated = fleet.get_ambulance(target.ambulance_id)
    assert updated.status == AmbulanceStatus.EN_ROUTE
    assert updated.current_assignment == "DISP-TEST-001"

    still_available_ids = {a.ambulance_id for a in fleet.get_available_ambulances()}
    assert target.ambulance_id not in still_available_ids


def test_set_all_unavailable_leaves_no_available_ambulances():
    assert fleet.get_available_ambulances(), "fixture assumption: fleet starts with availability"
    fleet.set_all_unavailable()
    assert fleet.get_available_ambulances() == []


def test_reset_fleet_restores_availability_after_mutation():
    fleet.set_all_unavailable()
    assert fleet.get_available_ambulances() == []
    fleet.reset_fleet()
    assert fleet.get_available_ambulances(), "reset should restore the original roster"


def test_get_ambulance_returns_none_for_unknown_id():
    assert fleet.get_ambulance("AMB-DOES-NOT-EXIST") is None
