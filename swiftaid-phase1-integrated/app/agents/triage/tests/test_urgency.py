from app.agents.triage.models import EmergencyCategory, UrgencyLevel
from app.agents.triage.services.urgency import predict_urgency


def test_unconsciousness_is_critical():
    level, score = predict_urgency(["unconsciousness"], EmergencyCategory.GENERAL_ER, intensity_bump=0)
    assert level == UrgencyLevel.CRITICAL
    assert score == 10


def test_no_symptoms_defaults_to_moderate():
    level, score = predict_urgency([], EmergencyCategory.GENERAL_ER, intensity_bump=0)
    assert level == UrgencyLevel.MODERATE
    assert score == 0


def test_intensity_bump_can_push_score_up_a_bucket():
    without_bump, score_without = predict_urgency(["fever"], EmergencyCategory.GENERAL_ER, intensity_bump=0)
    with_bump, score_with = predict_urgency(["fever"], EmergencyCategory.GENERAL_ER, intensity_bump=1)
    assert score_with == score_without + 1
    assert without_bump == UrgencyLevel.MODERATE  # fever alone is 3, still moderate either way in this case


def test_cardiac_category_floor_raises_low_scoring_symptom_to_high():
    # "sweating" alone only scores 3 (moderate), but CARDIAC has a HIGH floor.
    level, _score = predict_urgency(["sweating"], EmergencyCategory.CARDIAC, intensity_bump=0)
    assert level == UrgencyLevel.HIGH


def test_stroke_category_floor_raises_urgency():
    level, _score = predict_urgency(["dizziness"], EmergencyCategory.STROKE, intensity_bump=0)
    assert level == UrgencyLevel.HIGH


def test_score_never_exceeds_max():
    _level, score = predict_urgency(["unconsciousness"], EmergencyCategory.GENERAL_ER, intensity_bump=1)
    assert score <= 10


def test_urgency_uses_max_not_average_across_symptoms():
    # A trivial symptom (dizziness=3) alongside a critical one (unconsciousness=10)
    # must not be diluted by averaging.
    level, score = predict_urgency(["dizziness", "unconsciousness"], EmergencyCategory.GENERAL_ER, intensity_bump=0)
    assert level == UrgencyLevel.CRITICAL
    assert score == 10
