from app.agents.triage.models import EmergencyCategory, UrgencyLevel
from app.agents.triage.services.first_aid import build_first_aid, recommended_action


def test_critical_urgency_leads_with_call_tip():
    tips = build_first_aid(EmergencyCategory.CARDIAC, UrgencyLevel.CRITICAL, ["chest_pain"])
    assert tips[0] == "Call emergency services immediately."


def test_low_urgency_does_not_lead_with_call_tip():
    tips = build_first_aid(EmergencyCategory.GENERAL_ER, UrgencyLevel.LOW, [])
    assert tips[0] != "Call emergency services immediately."


def test_unconsciousness_adds_universal_safety_tips():
    tips = build_first_aid(EmergencyCategory.TRAUMA, UrgencyLevel.CRITICAL, ["unconsciousness"])
    assert any("food or water" in tip for tip in tips)
    assert any("airway" in tip.lower() for tip in tips)


def test_no_duplicate_tips():
    tips = build_first_aid(EmergencyCategory.RESPIRATORY, UrgencyLevel.CRITICAL, ["breathing_difficulty"])
    assert len(tips) == len(set(tips))


def test_recommended_action_maps_each_urgency_level():
    assert "call" in recommended_action(UrgencyLevel.CRITICAL).lower()
    assert "seek" in recommended_action(UrgencyLevel.HIGH).lower()
    assert "soon" in recommended_action(UrgencyLevel.MODERATE).lower()
    assert "consider" in recommended_action(UrgencyLevel.LOW).lower()
