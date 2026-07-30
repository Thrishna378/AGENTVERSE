from app.agents.triage.models import EmergencyCategory
from app.agents.triage.services.classification import classify


def test_cardiac_symptom_cluster_classifies_as_cardiac():
    category, confidence, matched = classify(
        ["chest_pain", "sweating", "radiating_pain"], pediatric_context=False
    )
    assert category == EmergencyCategory.CARDIAC
    assert matched == 3
    assert 0 < confidence <= 1


def test_stroke_symptoms_classify_as_stroke():
    category, _confidence, _matched = classify(["stroke_symptoms"], pediatric_context=False)
    assert category == EmergencyCategory.STROKE


def test_no_symptoms_and_no_pediatric_context_falls_back_to_general():
    category, confidence, matched = classify([], pediatric_context=False)
    assert category == EmergencyCategory.GENERAL_ER
    assert matched == 0
    assert confidence > 0  # never zero-confidence; always some floor


def test_no_symptoms_but_pediatric_context_classifies_as_pediatric():
    category, _confidence, _matched = classify([], pediatric_context=True)
    assert category == EmergencyCategory.PEDIATRIC


def test_more_matched_symptoms_increase_confidence():
    _cat_a, conf_a, _m = classify(["chest_pain"], pediatric_context=False)
    _cat_b, conf_b, _m = classify(["chest_pain", "sweating", "radiating_pain"], pediatric_context=False)
    assert conf_b > conf_a


def test_confidence_never_exceeds_ceiling():
    _category, confidence, _matched = classify(
        ["chest_pain", "sweating", "radiating_pain", "breathing_difficulty"], pediatric_context=False
    )
    assert confidence <= 0.97


def test_shared_symptom_routes_to_higher_scoring_category():
    # breathing_difficulty alone contributes to both RESPIRATORY (weight 4)
    # and CARDIAC/ALLERGIC_REACTION (weight 1) -- should classify RESPIRATORY.
    category, _confidence, _matched = classify(["breathing_difficulty"], pediatric_context=False)
    assert category == EmergencyCategory.RESPIRATORY
