from app.agents.triage.services.symptom_extraction import (
    detect_intensity_bump,
    detect_pediatric_context,
    extract_symptoms,
)


def test_extracts_cardiac_symptom_cluster():
    symptoms = extract_symptoms("My father has severe chest pain, sweating, and pain in the left arm.")
    assert "chest_pain" in symptoms
    assert "sweating" in symptoms
    assert "radiating_pain" in symptoms


def test_radiating_pain_matches_pain_in_the_left_arm():
    assert "radiating_pain" in extract_symptoms("She has pain in the left arm.")


def test_radiating_pain_matches_left_arm_pain():
    assert "radiating_pain" in extract_symptoms("He has left arm pain and nausea.")


def test_radiating_pain_matches_pain_radiating_to_the_arm():
    assert "radiating_pain" in extract_symptoms("There is pain radiating to the arm.")


def test_radiating_pain_matches_pain_down_the_left_arm():
    assert "radiating_pain" in extract_symptoms("He describes pain down the left arm.")


def test_radiating_pain_matches_radiating_arm_pain():
    assert "radiating_pain" in extract_symptoms("Patient reports radiating arm pain.")


def test_radiating_pain_still_matches_plain_arm_pain():
    assert "radiating_pain" in extract_symptoms("Just some arm pain since this morning.")


def test_radiating_pain_still_matches_jaw_pain():
    assert "radiating_pain" in extract_symptoms("He also mentions jaw pain.")


def test_radiating_pain_does_not_false_positive_on_unrelated_arm_mentions():
    assert "radiating_pain" not in extract_symptoms("He broke his arm falling off a ladder.")


def test_extracts_unconsciousness():
    symptoms = extract_symptoms("My mother is unconscious.")
    assert symptoms == ["unconsciousness"]


def test_extracts_stroke_symptoms_from_synonym():
    symptoms = extract_symptoms("My father suddenly can't speak.")
    assert "stroke_symptoms" in symptoms


def test_extracts_high_fever_for_child():
    symptoms = extract_symptoms("My child has high fever.")
    assert "high_fever" in symptoms


def test_no_symptoms_found_returns_empty_list():
    symptoms = extract_symptoms("We are just checking in, everyone is fine.")
    assert symptoms == []


def test_extraction_is_case_and_whitespace_insensitive():
    a = extract_symptoms("CHEST   PAIN and Sweating")
    b = extract_symptoms("chest pain and sweating")
    assert a == b


def test_intensity_bump_detected_for_severe():
    assert detect_intensity_bump("severe chest pain") == 1
    assert detect_intensity_bump("mild chest pain") == 0


def test_pediatric_context_detected():
    assert detect_pediatric_context("My baby won't stop crying and has a fever") is True
    assert detect_pediatric_context("My father has chest pain") is False
