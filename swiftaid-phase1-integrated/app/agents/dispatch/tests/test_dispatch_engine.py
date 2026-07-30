import pytest

from app.agents.dispatch.models import DispatchRequest, DispatchStatus, EmergencyType, HospitalRef, PatientLocation, Priority, Severity
from app.agents.dispatch.services import fleet
from app.agents.dispatch.services.dispatch_engine import (
    DispatchNotFoundError,
    NoAmbulanceAvailableError,
    get_dispatch_status,
    get_fleet_status,
    run_dispatch,
)


def _request(**overrides) -> DispatchRequest:
    base = dict(
        hospital=HospitalRef(hospital_id="HSP102", name="City Medical Center", latitude=12.973, longitude=77.596),
        patient=PatientLocation(latitude=12.9716, longitude=77.5946),
        emergency_type=EmergencyType.CARDIAC,
        severity=Severity.CRITICAL,
    )
    base.update(overrides)
    return DispatchRequest(**base)


@pytest.mark.asyncio
async def test_dispatch_returns_expected_shape():
    response = await run_dispatch(_request())

    assert response.dispatch_id.startswith("DISP-")
    assert response.status == DispatchStatus.DISPATCHED
    assert response.priority == Priority.HIGHEST
    assert response.eta_minutes >= 1
    assert response.selected_hospital == "City Medical Center"
    assert response.reasoning
    assert response.ambulance_id


@pytest.mark.asyncio
async def test_dispatch_marks_ambulance_unavailable_afterward():
    response = await run_dispatch(_request())
    assigned = fleet.get_ambulance(response.ambulance_id)
    assert assigned.current_assignment == response.dispatch_id

    still_available_ids = {a.ambulance_id for a in fleet.get_available_ambulances()}
    assert response.ambulance_id not in still_available_ids


@pytest.mark.asyncio
async def test_dispatch_ids_are_sequential_and_unique():
    first = await run_dispatch(_request())
    second = await run_dispatch(_request())
    assert first.dispatch_id != second.dispatch_id


@pytest.mark.asyncio
async def test_no_ambulances_available_raises_named_error():
    fleet.set_all_unavailable()
    with pytest.raises(NoAmbulanceAvailableError):
        await run_dispatch(_request())


@pytest.mark.asyncio
async def test_dispatch_status_lookup_after_dispatch():
    created = await run_dispatch(_request())
    status = await get_dispatch_status(created.dispatch_id)

    assert status.dispatch_id == created.dispatch_id
    assert status.ambulance_id == created.ambulance_id
    assert status.status == DispatchStatus.DISPATCHED
    assert status.priority == Priority.HIGHEST


@pytest.mark.asyncio
async def test_dispatch_status_lookup_for_unknown_id_raises_named_error():
    with pytest.raises(DispatchNotFoundError):
        await get_dispatch_status("DISP-DOES-NOT-EXIST")


@pytest.mark.asyncio
async def test_moderate_severity_maps_to_medium_priority():
    response = await run_dispatch(_request(severity=Severity.MODERATE, emergency_type=EmergencyType.GENERAL))
    assert response.priority == Priority.MEDIUM


@pytest.mark.asyncio
async def test_fleet_status_reflects_dispatch():
    before = await get_fleet_status()
    await run_dispatch(_request())
    after = await get_fleet_status()

    assert after.available_count == before.available_count - 1
    assert after.total_ambulances == before.total_ambulances
