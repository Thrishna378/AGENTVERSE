from app.agents.dispatch.models import Ambulance, AmbulanceStatus, EmergencyType, Severity, VehicleType
from app.agents.dispatch.services.scoring import score_ambulance


def _ambulance(**overrides) -> Ambulance:
    base = dict(
        ambulance_id="AMB-TEST",
        driver_name="Test Driver",
        latitude=12.97,
        longitude=77.59,
        status=AmbulanceStatus.AVAILABLE,
        fuel_level=80,
        vehicle_type=VehicleType.ADVANCED,
        equipment=["first_aid_kit", "oxygen", "cardiac_monitor", "defibrillator", "advanced_life_support"],
        current_assignment=None,
    )
    base.update(overrides)
    return Ambulance(**base)


def test_score_is_within_bounds():
    result = score_ambulance(_ambulance(), distance_km=2.0, eta_minutes=5, emergency_type=EmergencyType.CARDIAC, severity=Severity.SERIOUS)
    assert 0 <= result.total_score <= 100


def test_closer_eta_scores_higher_all_else_equal():
    near = score_ambulance(_ambulance(), distance_km=1.0, eta_minutes=3, emergency_type=EmergencyType.GENERAL, severity=Severity.MODERATE)
    far = score_ambulance(_ambulance(), distance_km=1.0, eta_minutes=25, emergency_type=EmergencyType.GENERAL, severity=Severity.MODERATE)
    assert near.total_score > far.total_score


def test_fully_equipped_ambulance_beats_unequipped_for_same_eta():
    equipped = score_ambulance(
        _ambulance(equipment=["first_aid_kit", "oxygen", "cardiac_monitor", "defibrillator"]),
        distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.CARDIAC, severity=Severity.SERIOUS,
    )
    unequipped = score_ambulance(
        _ambulance(equipment=["first_aid_kit", "oxygen"]),
        distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.CARDIAC, severity=Severity.SERIOUS,
    )
    assert equipped.total_score > unequipped.total_score


def test_general_emergency_has_no_hard_equipment_requirement():
    basic = score_ambulance(
        _ambulance(equipment=["first_aid_kit", "oxygen"]),
        distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.GENERAL, severity=Severity.MODERATE,
    )
    assert "not equipped" not in basic.reasoning


def test_critical_severity_requires_advanced_life_support_equipment():
    with_als = score_ambulance(
        _ambulance(equipment=["first_aid_kit", "oxygen", "advanced_life_support"]),
        distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.GENERAL, severity=Severity.CRITICAL,
    )
    without_als = score_ambulance(
        _ambulance(equipment=["first_aid_kit", "oxygen"]),
        distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.GENERAL, severity=Severity.CRITICAL,
    )
    assert with_als.total_score > without_als.total_score


def test_higher_fuel_scores_higher_all_else_equal():
    full_tank = score_ambulance(_ambulance(fuel_level=95), distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.GENERAL, severity=Severity.MODERATE)
    low_tank = score_ambulance(_ambulance(fuel_level=10), distance_km=3.0, eta_minutes=6, emergency_type=EmergencyType.GENERAL, severity=Severity.MODERATE)
    assert full_tank.total_score > low_tank.total_score


def test_reasoning_is_nonempty_and_mentions_score():
    result = score_ambulance(_ambulance(), distance_km=2.0, eta_minutes=5, emergency_type=EmergencyType.CARDIAC, severity=Severity.SERIOUS)
    assert result.reasoning
    assert str(result.total_score) in result.reasoning
