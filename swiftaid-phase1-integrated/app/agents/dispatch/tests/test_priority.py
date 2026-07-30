from app.agents.dispatch.models import Priority, Severity
from app.agents.dispatch.services.priority import determine_priority, requires_advanced_life_support


def test_critical_maps_to_highest():
    assert determine_priority(Severity.CRITICAL) == Priority.HIGHEST


def test_serious_maps_to_high():
    assert determine_priority(Severity.SERIOUS) == Priority.HIGH


def test_moderate_maps_to_medium():
    assert determine_priority(Severity.MODERATE) == Priority.MEDIUM


def test_low_maps_to_low():
    assert determine_priority(Severity.LOW) == Priority.LOW


def test_every_severity_has_a_priority_mapping():
    for severity in Severity:
        assert determine_priority(severity) is not None


def test_only_critical_requires_advanced_life_support():
    assert requires_advanced_life_support(Severity.CRITICAL) is True
    assert requires_advanced_life_support(Severity.SERIOUS) is False
    assert requires_advanced_life_support(Severity.MODERATE) is False
    assert requires_advanced_life_support(Severity.LOW) is False
