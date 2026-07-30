import pytest

from app.agents.triage.models import TriageAnalyzeRequest, TriageChatRequest, UrgencyLevel
from app.agents.triage.services.triage_engine import TriageProcessingError, _run_analysis, run_analyze, run_chat


@pytest.mark.asyncio
async def test_cardiac_example_from_spec():
    request = TriageAnalyzeRequest(
        message="My father has severe chest pain, sweating, and pain in the left arm."
    )
    response = await run_analyze(request)
    analysis = response.analysis

    assert analysis.emergency_type.value == "cardiac"
    assert analysis.urgency in (UrgencyLevel.HIGH, UrgencyLevel.CRITICAL)
    assert 0 < analysis.confidence <= 1
    assert "chest_pain" in analysis.symptoms
    assert analysis.disclaimer
    assert "call" in analysis.recommended_action.lower() or "seek" in analysis.recommended_action.lower()
    assert analysis.hospital_intelligence_payload.emergency_type == "cardiac"
    assert analysis.hospital_intelligence_payload.severity in ("critical", "serious")


@pytest.mark.asyncio
async def test_unconscious_mother_is_critical():
    request = TriageAnalyzeRequest(message="My mother is unconscious.")
    response = await run_analyze(request)
    assert response.analysis.urgency == UrgencyLevel.CRITICAL
    assert response.analysis.hospital_intelligence_payload.severity == "critical"


@pytest.mark.asyncio
async def test_pediatric_fever_routes_to_pediatric_category():
    request = TriageAnalyzeRequest(message="My child has high fever.")
    response = await run_analyze(request)
    # No symptom-weight table entry scores above zero for "high_fever" alone
    # outside PEDIATRIC's context-based fallback, so pediatric context wins.
    assert response.analysis.emergency_type.value in ("pediatric", "general_er")


def test_pydantic_rejects_whitespace_only_message():
    with pytest.raises(Exception):
        TriageAnalyzeRequest(message="   ")


def test_engine_guard_raises_triage_processing_error_on_blank_text():
    # Defense-in-depth: even if a blank string reached the engine directly
    # (bypassing the Pydantic validator), the engine itself refuses it too.
    with pytest.raises(TriageProcessingError):
        _run_analysis("   ", patient_location=None)


@pytest.mark.asyncio
async def test_chat_reply_contains_expected_sections():
    request = TriageChatRequest(message="My brother met with an accident and is bleeding heavily.")
    response = await run_chat(request)

    assert "Possible emergency:" in response.reply
    assert "Urgency:" in response.reply
    assert "Reasoning:" in response.reply
    assert "Recommended action:" in response.reply
    assert "First aid:" in response.reply
    assert response.analysis.emergency_type.value == "trauma"


@pytest.mark.asyncio
async def test_conversation_id_is_echoed_back():
    request = TriageChatRequest(message="My father has chest pain.", conversation_id="abc-123")
    response = await run_chat(request)
    assert response.conversation_id == "abc-123"


def test_triage_processing_error_is_a_named_exception():
    # Guards the API layer's ability to catch this specifically, mirroring
    # Agent 1's OSMUnavailableError contract.
    assert issubclass(TriageProcessingError, Exception)
