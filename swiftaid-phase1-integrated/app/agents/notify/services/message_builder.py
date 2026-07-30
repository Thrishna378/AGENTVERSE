"""
Builds the human-readable notification text for each channel.

Kept as pure string-formatting functions with no I/O and no randomness,
so message content is 100% deterministic for a given input — required
for the test suite (see tests/test_message_builder.py) and for demo
reproducibility. This is the one place that knows what an SMS vs a
WhatsApp vs a hospital alert should *say*; services/delivery.py only
knows how to "send" whatever text it's given.
"""
from __future__ import annotations

from app.agents.notify.models import AmbulanceInfo, EmergencyType, HospitalInfo, Urgency

_EMERGENCY_TYPE_LABELS: dict[EmergencyType, str] = {
    EmergencyType.TRAUMA: "a possible trauma emergency",
    EmergencyType.CARDIAC: "a possible cardiac emergency",
    EmergencyType.STROKE: "a possible stroke",
    EmergencyType.RESPIRATORY: "a possible respiratory emergency",
    EmergencyType.PEDIATRIC: "a pediatric emergency",
    EmergencyType.OBSTETRIC: "an obstetric emergency",
    EmergencyType.BURN: "a possible burn injury",
    EmergencyType.POISONING: "a possible poisoning",
    EmergencyType.GENERAL: "a medical emergency",
}


def describe_emergency_type(emergency_type: EmergencyType) -> str:
    return _EMERGENCY_TYPE_LABELS[emergency_type]


def build_sms(
    patient_name: str,
    emergency_type: EmergencyType,
    hospital: HospitalInfo,
    ambulance: AmbulanceInfo,
    tracking_url: str,
) -> str:
    """Short, plain-text alert — kept under typical SMS-segment length."""
    return (
        "SwiftAid Emergency Alert\n\n"
        f"{patient_name} has been identified as {describe_emergency_type(emergency_type)}.\n\n"
        "Ambulance ETA:\n"
        f"{ambulance.eta_minutes} minutes\n\n"
        "Destination:\n"
        f"{hospital.name}\n\n"
        "Please proceed immediately if possible.\n\n"
        "Track:\n"
        f"{tracking_url}"
    )


def build_whatsapp(
    patient_name: str,
    emergency_type: EmergencyType,
    hospital: HospitalInfo,
    ambulance: AmbulanceInfo,
    tracking_url: str,
) -> str:
    """Slightly richer than the SMS version (lightweight markdown +
    emoji, as WhatsApp supports both) but conveys the same facts, in the
    same order, so the two channels never disagree about what happened."""
    return (
        "*SwiftAid Emergency Alert* 🚑\n\n"
        f"{patient_name} has been identified as {describe_emergency_type(emergency_type)}.\n\n"
        f"*Ambulance ETA:* {ambulance.eta_minutes} minutes\n"
        f"*Destination:* {hospital.name}\n"
        f"*Address:* {hospital.address}\n\n"
        "Please proceed immediately if possible.\n\n"
        f"*Live tracking:* {tracking_url}"
    )


def build_hospital_alert(
    patient_name: str,
    emergency_type: EmergencyType,
    urgency: Urgency,
    ambulance: AmbulanceInfo,
    hospital: HospitalInfo,
    tracking_url: str,
) -> str:
    """Notification sent to the receiving hospital's alert system.
    Framed for clinical/operations staff, not the family — leads with
    urgency and ETA rather than a reassuring tone."""
    return (
        "SwiftAid Incoming Patient Alert\n\n"
        f"Patient: {patient_name}\n"
        f"Emergency type: {emergency_type.value} (urgency: {urgency.value})\n"
        f"Ambulance: {ambulance.ambulance_id} (driver: {ambulance.driver_name})\n"
        f"ETA: {ambulance.eta_minutes} minutes\n"
        f"Destination: {hospital.name}, {hospital.address}\n\n"
        f"Live tracking: {tracking_url}"
    )
