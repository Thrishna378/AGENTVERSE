"""
Deterministic, rule-based symptom extraction from free-text emergency
descriptions.

No I/O, no randomness, no ML model — a plain dictionary of canonical
symptom -> surface-form synonyms, matched against the lowercased message.
This mirrors Agent 1's `scoring.py` design goal: a pure function is
trivially unit-testable, and every extracted symptom can be traced back to
the exact phrase that triggered it.

Swapping this module for an LLM-backed extractor later should require no
changes outside this file — `extract_symptoms` is the entire contract
(free text in, canonical symptom tags out).
"""
from __future__ import annotations

import re

# Canonical symptom tag -> surface forms that should trigger it.
# Longer/more specific phrases are matched in addition to short ones, so
# "pain in the left arm" and "arm pain" both resolve to "radiating_pain".
_SYMPTOM_SYNONYMS: dict[str, list[str]] = {
    "chest_pain": ["chest pain", "pain in chest", "tightness in chest", "chest pressure"],
    # radiating_pain uses regex patterns (not plain substrings) because the
    # arm/jaw/back qualifier and the "left"/"right"/"radiating" wording can
    # appear in several orders (e.g. "pain in the left arm" vs "left arm
    # pain" vs "pain radiating to the arm") — a fixed phrase list keeps
    # missing real-world variants like these. See test_symptom_extraction.py
    # for the full set of covered variants.
    "radiating_pain": [
        r"pain (?:in|down) (?:the )?(?:left |right )?arm",       # "pain in the left arm", "pain down the arm"
        r"(?:left |right )?arm pain",                             # "arm pain", "left arm pain"
        r"pain radiating (?:to|down) (?:the )?(?:left |right )?arm",  # "pain radiating to the arm"
        r"radiating (?:arm |left arm |right arm )?pain",          # "radiating arm pain"
        r"jaw pain",
        r"pain in (?:the )?jaw",
        r"back pain radiating",
    ],
    "sweating": ["sweating", "cold sweat", "clammy skin", "profuse sweating"],
    "breathing_difficulty": [
        "difficulty breathing", "can't breathe", "cannot breathe", "shortness of breath",
        "trouble breathing", "gasping for air", "breathing difficulty", "struggling to breathe",
        "not breathing",
    ],
    "unconsciousness": [
        "unconscious", "passed out", "not responding", "unresponsive",
        "fainted", "won't wake up", "not waking up", "loss of consciousness",
    ],
    "bleeding": ["bleeding", "blood loss", "blood everywhere", "heavy bleeding", "hemorrhage", "bleeding heavily"],
    "burns": ["burn", "burned", "burnt", "scalded", "burn injury"],
    "seizures": ["seizure", "seizures", "convulsions", "convulsing", "fitting", "fit"],
    "fractures": ["fracture", "broken bone", "broken arm", "broken leg", "bone sticking out", "deformed limb"],
    "stroke_symptoms": [
        "can't speak", "cannot speak", "slurred speech", "face drooping",
        "one side weak", "one-sided weakness", "sudden confusion", "sudden numbness",
        "drooping face", "difficulty speaking",
    ],
    "numbness": ["numbness", "numb", "tingling", "loss of feeling"],
    "severe_headache": ["worst headache", "severe headache", "sudden headache", "thunderclap headache"],
    "dizziness": ["dizziness", "dizzy", "lightheaded", "vertigo"],
    "allergic_reaction": [
        "allergic reaction", "hives", "swelling of the face", "swelling of the throat",
        "throat closing", "anaphylaxis", "face swelling", "rash and swelling",
    ],
    "fever": ["fever", "temperature", "feeling hot and feverish"],
    "high_fever": ["high fever", "very high temperature", "burning up"],
    "vomiting": ["vomiting", "throwing up", "nausea and vomiting"],
    "abdominal_pain": ["abdominal pain", "stomach pain", "belly pain", "severe stomach ache"],
    "poisoning_ingestion": [
        "swallowed poison", "ingested chemical", "drug overdose", "swallowed pills",
        "food poisoning", "ate something poisonous", "overdose",
    ],
    "accident_trauma": [
        "accident", "car accident", "fell down", "fell from", "hit by a car",
        "collision", "crushed", "run over",
    ],
    "labor_signs": ["contractions", "water broke", "going into labor", "in labor"],
}

# Modifier words that indicate heightened severity of whatever symptom they
# accompany. Detected separately from symptoms themselves so "severe" can
# amplify urgency without being treated as its own symptom.
_INTENSITY_WORDS = ["severe", "sudden", "suddenly", "extreme", "worst", "unbearable", "profuse", "heavy", "heavily"]

# Age-context words that flag a pediatric patient even when no pediatric-
# specific symptom keyword is present.
_PEDIATRIC_CONTEXT_WORDS = ["child", "children", "kid", "infant", "baby", "toddler", "newborn"]


def _normalize(text: str) -> str:
    """Lowercase and collapse whitespace so phrase matching is robust to
    incidental punctuation/spacing differences in free text."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def extract_symptoms(message: str) -> list[str]:
    """
    Return the sorted list of canonical symptom tags found in `message`.

    Matching is regex-search-based on a normalized message: most entries in
    _SYMPTOM_SYNONYMS are plain phrases (matched literally, since they
    contain no regex metacharacters), while a few — like radiating_pain —
    use small regex patterns to cover word-order variants. Deliberately
    simple: a hackathon-appropriate rule engine, not an NLP model. See
    module docstring for how this stays swappable.
    """
    normalized = _normalize(message)
    found: set[str] = set()
    for symptom, phrases in _SYMPTOM_SYNONYMS.items():
        if any(re.search(phrase, normalized) for phrase in phrases):
            found.add(symptom)
    return sorted(found)


def detect_intensity_bump(message: str) -> int:
    """Return 1 if an intensity word is present, else 0. Kept as a single
    bump (not additive per word) so repeated emphasis can't runaway-inflate
    urgency — see services/urgency.py."""
    normalized = _normalize(message)
    return 1 if any(word in normalized for word in _INTENSITY_WORDS) else 0


def detect_pediatric_context(message: str) -> bool:
    """True if the message references a child/infant patient, independent
    of which symptoms are present."""
    normalized = _normalize(message)
    return any(word in normalized for word in _PEDIATRIC_CONTEXT_WORDS)
