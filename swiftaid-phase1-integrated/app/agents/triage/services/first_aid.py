"""
Maps an emergency category (and urgency) to simple, safe, generic first-aid
guidance.

Deliberately conservative: every tip here is the kind of advice a layperson
can act on without special training, and nothing here constitutes a
diagnosis or a treatment plan. `build_first_aid` always appends the
"call emergency services" tip first for CRITICAL/HIGH urgency, since acting
on that instruction matters more than any category-specific tip.
"""
from __future__ import annotations

from app.agents.triage.models import EmergencyCategory, UrgencyLevel

_CATEGORY_TIPS: dict[EmergencyCategory, list[str]] = {
    EmergencyCategory.CARDIAC: [
        "Keep the person calm, seated or half-lying down, and still.",
        "Loosen tight clothing around the neck and chest.",
        "Do not let the person eat, drink, or exert themselves.",
    ],
    EmergencyCategory.STROKE: [
        "Note the time symptoms started — this matters for treatment.",
        "Keep the person still; do not give food, water, or medication.",
        "If they are lying down, turn them onto their side if vomiting occurs.",
    ],
    EmergencyCategory.TRAUMA: [
        "Do not move the person unless they are in immediate danger.",
        "Apply firm, direct pressure to any visible bleeding with a clean cloth.",
        "Keep the person still and warm while waiting for help.",
    ],
    EmergencyCategory.BURN: [
        "Cool the burn under lukewarm (not ice-cold) running water for several minutes.",
        "Remove nearby jewelry or tight clothing before swelling starts.",
        "Do not apply ice, butter, or ointments to the burn.",
    ],
    EmergencyCategory.POISONING: [
        "Do not induce vomiting unless a poison control service tells you to.",
        "Keep the substance/container to show responders if possible.",
        "Keep the person calm and still.",
    ],
    EmergencyCategory.RESPIRATORY: [
        "Help the person sit upright, which usually makes breathing easier.",
        "Loosen any tight clothing.",
        "If they have a prescribed inhaler, help them use it.",
    ],
    EmergencyCategory.PEDIATRIC: [
        "Keep the child calm; a caregiver's calm presence helps a lot.",
        "Do not give food, water, or medication without medical guidance.",
        "Keep the child warm and still while help is on the way.",
    ],
    EmergencyCategory.OBSTETRIC: [
        "Keep the person lying down on their side, if comfortable.",
        "Time contractions if possible.",
        "Do not attempt to delay delivery if it is clearly progressing.",
    ],
    EmergencyCategory.NEUROLOGICAL: [
        "If a seizure is occurring, clear the area of hard or sharp objects.",
        "Do not hold the person down or put anything in their mouth.",
        "Turn them gently onto their side once movement stops.",
    ],
    EmergencyCategory.ALLERGIC_REACTION: [
        "If they have a prescribed epinephrine auto-injector, help them use it.",
        "Have the person sit upright if breathing is difficult, or lie flat if feeling faint.",
        "Remove the triggering substance/food if it's still present and safe to do so.",
    ],
    EmergencyCategory.GENERAL_ER: [
        "Keep the person comfortable, calm, and still.",
        "Monitor for any worsening of symptoms.",
    ],
}

_UNIVERSAL_UNCONSCIOUS_TIP = "Do not give food or water if the person is unconscious or unable to swallow safely."
_UNIVERSAL_AIRWAY_TIP = "Keep the airway clear; tilt the head back gently if breathing is not obstructed by injury."
_UNIVERSAL_CALL_TIP = "Call emergency services immediately."


def build_first_aid(
    category: EmergencyCategory,
    urgency: UrgencyLevel,
    symptoms: list[str],
) -> list[str]:
    """Assemble an ordered first-aid tip list: urgent call-to-action first
    (when warranted), category-specific tips next, universal safety tips
    last."""
    tips: list[str] = []

    if urgency in (UrgencyLevel.CRITICAL, UrgencyLevel.HIGH):
        tips.append(_UNIVERSAL_CALL_TIP)

    tips.extend(_CATEGORY_TIPS.get(category, _CATEGORY_TIPS[EmergencyCategory.GENERAL_ER]))

    if "unconsciousness" in symptoms:
        tips.append(_UNIVERSAL_UNCONSCIOUS_TIP)
    if "breathing_difficulty" in symptoms or "unconsciousness" in symptoms:
        tips.append(_UNIVERSAL_AIRWAY_TIP)

    if urgency == UrgencyLevel.MODERATE and _UNIVERSAL_CALL_TIP not in tips:
        tips.append("Contact a doctor or nearby clinic promptly if symptoms continue.")
    if urgency == UrgencyLevel.LOW and _UNIVERSAL_CALL_TIP not in tips:
        tips.append("This does not appear immediately life-threatening, but monitor closely.")

    # De-duplicate while preserving order (e.g. category tips could overlap
    # with universal tips in edge cases).
    seen: set[str] = set()
    deduped = []
    for tip in tips:
        if tip not in seen:
            seen.add(tip)
            deduped.append(tip)
    return deduped


def recommended_action(urgency: UrgencyLevel) -> str:
    return {
        UrgencyLevel.CRITICAL: "Call emergency services immediately.",
        UrgencyLevel.HIGH: "Seek emergency medical care as soon as possible.",
        UrgencyLevel.MODERATE: "Seek medical attention soon and monitor closely for worsening symptoms.",
        UrgencyLevel.LOW: "Consider consulting a doctor if symptoms persist or worsen.",
    }[urgency]
