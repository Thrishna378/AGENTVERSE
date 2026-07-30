from app.agents.hospital.models import HospitalCandidate
from app.agents.hospital.services.scoring import score_candidate


def _candidate(**overrides) -> HospitalCandidate:
    base = dict(
        osm_id="node/1",
        name="Test Hospital",
        latitude=10.0,
        longitude=20.0,
        distance_km=2.0,
        address=None,
        data_source="osm",
        emergency_beds_available=3,
        icu_beds_available=1,
        estimated_wait_minutes=15,
        has_specialist_match=True,
        specialties=["general_er"],
    )
    base.update(overrides)
    return HospitalCandidate(**base)


def test_score_is_within_bounds():
    result = score_candidate(_candidate())
    assert 0 <= result.recommendation_score <= 100
    assert 0 <= result.confidence_percent <= 100


def test_closer_hospital_scores_higher_all_else_equal():
    near = score_candidate(_candidate(distance_km=1.0))
    far = score_candidate(_candidate(distance_km=12.0))
    assert near.recommendation_score > far.recommendation_score


def test_zero_beds_tanks_confidence():
    full = score_candidate(_candidate(emergency_beds_available=0))
    open_beds = score_candidate(_candidate(emergency_beds_available=5))
    assert full.confidence_percent < open_beds.confidence_percent


def test_specialist_mismatch_lowers_score():
    matched = score_candidate(_candidate(has_specialist_match=True))
    unmatched = score_candidate(_candidate(has_specialist_match=False))
    assert matched.recommendation_score > unmatched.recommendation_score


def test_simulated_source_has_lower_confidence_than_live():
    live = score_candidate(_candidate(data_source="osm"))
    simulated = score_candidate(_candidate(data_source="simulated_fallback"))
    assert live.confidence_percent > simulated.confidence_percent


def test_reasoning_is_nonempty_and_mentions_score():
    result = score_candidate(_candidate())
    assert result.reasoning
    assert str(result.recommendation_score) in result.reasoning


def test_factor_breakdown_keys_match_weights():
    result = score_candidate(_candidate())
    expected_keys = {"distance", "bed_availability", "icu_availability", "wait_time", "specialist_match"}
    assert set(result.factor_breakdown.keys()) == expected_keys
