"""
Maps patient `Severity` onto a dispatch `Priority`.

Pure lookup, no I/O — kept as its own module (rather than inlined in the
engine) for the same reason Agent 2 has a dedicated hospital_mapping.py:
a vocabulary translation deserves its own file and its own tests, since
it's the kind of thing that quietly drifts if it's buried elsewhere.

Agent 1 only ever emits "critical" / "serious" / "moderate" as severity,
so HIGHEST/HIGH/MEDIUM are the values actually reachable through the
SwiftAid pipeline today. LOW is accepted for forward compatibility with
any future caller that isn't Agent 1 (e.g. a non-emergency transport
request), rather than rejecting a legitimate value outright.
"""
from __future__ import annotations

from app.agents.dispatch.models import Priority, Severity

_SEVERITY_TO_PRIORITY: dict[Severity, Priority] = {
    Severity.CRITICAL: Priority.HIGHEST,
    Severity.SERIOUS: Priority.HIGH,
    Severity.MODERATE: Priority.MEDIUM,
    Severity.LOW: Priority.LOW,
}


def determine_priority(severity: Severity) -> Priority:
    return _SEVERITY_TO_PRIORITY[severity]


def requires_advanced_life_support(severity: Severity) -> bool:
    """Critical patients should preferentially get an ALS/ICU-capable unit,
    not just the nearest one. Mirrors Agent 1's `_infer_requires_icu`."""
    return severity == Severity.CRITICAL
