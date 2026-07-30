"""
In-memory ambulance fleet simulation.

Unlike Agent 1's per-hospital simulation (randomized but seeded per
`osm_id`), this fleet is a fixed, hand-authored roster: a real dispatch
service's fleet is a known, finite set of physical vehicles, not something
to be randomly generated per request. Keeping it a static list makes the
fleet trivially "deterministic fleet simulation" (see tests/test_fleet.py)
and lets the demo data read like a plausible city ambulance service rather
than noise.

State (status, current_assignment) is mutated as dispatches happen, which
is why — unlike Agent 1 and Agent 2, which are fully stateless — this
module holds process-lifetime in-memory state. `reset_fleet()` exists
specifically so tests can restore a clean baseline between cases (see
tests/conftest.py).
"""
from __future__ import annotations

from app.agents.dispatch.models import Ambulance, AmbulanceStatus, VehicleType

# Equipment each vehicle type carries. ADVANCED and ICU units carry
# everything BASIC carries, plus tier-appropriate extras — mirrors how a
# real ALS/ICU unit is a superset-equipped BLS unit, not a different one.
_BASIC_EQUIPMENT = ["first_aid_kit", "oxygen", "stretcher", "spinal_board"]
_ADVANCED_EQUIPMENT = _BASIC_EQUIPMENT + [
    "cardiac_monitor", "defibrillator", "advanced_life_support", "iv_kit"
]
_ICU_EQUIPMENT = _ADVANCED_EQUIPMENT + [
    "ventilator", "icu_bed", "infusion_pump"
]

_SPECIALIZED_EQUIPMENT: dict[str, list[str]] = {
    "trauma_kit": [],
    "pediatric_kit": [],
    "obstetric_kit": [],
    "burn_kit": [],
    "toxicology_kit": [],
}


def _fleet_roster() -> list[Ambulance]:
    """The fixed roster. Coordinates are offsets around a generic city
    center so distance calculations produce varied, realistic results
    regardless of where a given demo patient is located."""
    return [
        Ambulance(
            ambulance_id="AMB-01",
            driver_name="Ravi Kumar",
            latitude=12.9716, longitude=77.5946,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=88,
            vehicle_type=VehicleType.ICU,
            equipment=sorted(set(_ICU_EQUIPMENT + ["cardiac_monitor", "trauma_kit"])),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-02",
            driver_name="Anita Sharma",
            latitude=12.9352, longitude=77.6146,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=64,
            vehicle_type=VehicleType.ADVANCED,
            equipment=sorted(set(_ADVANCED_EQUIPMENT + ["trauma_kit"])),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-03",
            driver_name="Suresh Patel",
            latitude=13.0067, longitude=77.5667,
            status=AmbulanceStatus.EN_ROUTE,
            fuel_level=45,
            vehicle_type=VehicleType.BASIC,
            equipment=sorted(_BASIC_EQUIPMENT),
            current_assignment="DISP-20260101-001",
        ),
        Ambulance(
            ambulance_id="AMB-04",
            driver_name="Meera Nair",
            latitude=12.9141, longitude=77.6408,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=91,
            vehicle_type=VehicleType.ADVANCED,
            equipment=sorted(set(_ADVANCED_EQUIPMENT + ["pediatric_kit", "obstetric_kit"])),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-05",
            driver_name="Farhan Ahmed",
            latitude=12.9784, longitude=77.6408,
            status=AmbulanceStatus.MAINTENANCE,
            fuel_level=12,
            vehicle_type=VehicleType.BASIC,
            equipment=sorted(_BASIC_EQUIPMENT),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-06",
            driver_name="Priya Iyer",
            latitude=12.9611, longitude=77.5794,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=77,
            vehicle_type=VehicleType.BASIC,
            equipment=sorted(set(_BASIC_EQUIPMENT + ["burn_kit"])),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-07",
            driver_name="Ravi Kumar",
            latitude=12.9698, longitude=77.7500,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=55,
            vehicle_type=VehicleType.ICU,
            equipment=sorted(set(_ICU_EQUIPMENT + ["cardiac_monitor"])),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-08",
            driver_name="Divya Reddy",
            latitude=12.9250, longitude=77.5000,
            status=AmbulanceStatus.BUSY,
            fuel_level=33,
            vehicle_type=VehicleType.ADVANCED,
            equipment=sorted(set(_ADVANCED_EQUIPMENT + ["toxicology_kit"])),
            current_assignment="DISP-20260101-002",
        ),
        Ambulance(
            ambulance_id="AMB-09",
            driver_name="Karthik Rao",
            latitude=13.0300, longitude=77.6200,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=99,
            vehicle_type=VehicleType.BASIC,
            equipment=sorted(_BASIC_EQUIPMENT),
            current_assignment=None,
        ),
        Ambulance(
            ambulance_id="AMB-10",
            driver_name="Lakshmi Menon",
            latitude=12.8900, longitude=77.6000,
            status=AmbulanceStatus.AVAILABLE,
            fuel_level=8,
            vehicle_type=VehicleType.ADVANCED,
            equipment=sorted(set(_ADVANCED_EQUIPMENT + ["pediatric_kit"])),
            current_assignment=None,
        ),
    ]


class _FleetStore:
    """Process-lifetime mutable store, keyed by ambulance_id."""

    def __init__(self) -> None:
        self._by_id: dict[str, Ambulance] = {a.ambulance_id: a for a in _fleet_roster()}

    def reset(self) -> None:
        self._by_id = {a.ambulance_id: a for a in _fleet_roster()}

    def all(self) -> list[Ambulance]:
        return list(self._by_id.values())

    def available(self) -> list[Ambulance]:
        return [a for a in self._by_id.values() if a.status == AmbulanceStatus.AVAILABLE]

    def get(self, ambulance_id: str) -> Ambulance | None:
        return self._by_id.get(ambulance_id)

    def assign(self, ambulance_id: str, dispatch_id: str) -> None:
        amb = self._by_id.get(ambulance_id)
        if amb is None:
            return
        self._by_id[ambulance_id] = amb.model_copy(
            update={"status": AmbulanceStatus.EN_ROUTE, "current_assignment": dispatch_id}
        )

    def set_all_unavailable(self) -> None:
        """Test/demo helper to exercise the "no ambulances available" path."""
        for ambulance_id, amb in list(self._by_id.items()):
            if amb.status == AmbulanceStatus.AVAILABLE:
                self._by_id[ambulance_id] = amb.model_copy(update={"status": AmbulanceStatus.BUSY})


_store = _FleetStore()


def get_all_ambulances() -> list[Ambulance]:
    return _store.all()


def get_available_ambulances() -> list[Ambulance]:
    return _store.available()


def get_ambulance(ambulance_id: str) -> Ambulance | None:
    return _store.get(ambulance_id)


def assign_ambulance(ambulance_id: str, dispatch_id: str) -> None:
    _store.assign(ambulance_id, dispatch_id)


def set_all_unavailable() -> None:
    _store.set_all_unavailable()


def reset_fleet() -> None:
    _store.reset()
