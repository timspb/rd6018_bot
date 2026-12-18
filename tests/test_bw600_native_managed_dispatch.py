"""Candidate 0.18 full CC API envelope, source-only synthetic owner."""
import asyncio
from dataclasses import replace
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from runtime.discharge.bw600_capability import BW600Assembly
from integrations.bw600_cc.native_managed_dispatch import (
    ManagedCCReadback, ManagedCCSettings, ExistingOwnerManagedCCDispatch,
)
from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, Scope, resolve_cc,
)
from runtime.discharge.cc_operation_ownership import (
    LoadOwnership, ManagedLoadBinding,
)
from runtime.discharge.cdc_interlock import Request


class ExistingLock:
    def __init__(self):
        self.calls = 0

    async def run(self, fn):
        self.calls += 1
        await fn()


def make(*, scope=Scope.PACK, current=3.6, cutoff=None, max_seconds=72000,
         accepted=True, manual=False, services=True):
    source = BatteryCCSource("leoch72", 72, 6, 12, "reviewed-C20:72Ah")
    if cutoff is None:
        p = resolve_cc(source, CCSelection(scope, ProfileKind.STANDARD))
    else:
        p = resolve_cc(source, CCSelection(
            scope, ProfileKind.CUSTOM, current, cutoff,
        ))
    settings=ManagedCCSettings(p, max_seconds, BW600Assembly(1, 'verified:synthetic:Host0'))
    port=SimpleNamespace(_guard_owner_lock=ExistingLock())
    owner=SimpleNamespace(port=port, physical_acceptance_proven=accepted)
    client=SimpleNamespace(execute_service=AsyncMock())
    ownership=(LoadOwnership.manual() if manual else LoadOwnership.managed(
        ManagedLoadBinding(
            "D18:managed", "BW600:one", "port:original",
            "accepted:D18:start", "native:epoch",
        ),
    ))
    names=("start_cc_managed","stop_cc_managed","renew_cc_managed")
    catalog=[SimpleNamespace(name=name) for name in names] if services else []
    def build():
        return ExistingOwnerManagedCCDispatch(
            client=client, services=catalog, ownership=ownership,
            session_id="D18:managed", device_reference="BW600:one",
            native_generation="native:epoch", accepted_owner=owner,
            port=port, settings=settings,
        )
    return build, client, port


def readback(*, scope=Scope.PACK, **changes):
    defaults=dict(
        source_voltage_v=12.8 if scope is Scope.PACK else 2.45,
        source_monotonic_s=monotonic(),
        native_connection_generation="native:epoch",
        run_off_proven=True, rd_off_proven=True,
        charge_path_nonconducting_proven=True, mode_cc=True,
        measured_load_current_a=0.0, setpoint_centiamps=360,
        cutoff_centivolts=1050 if scope is Scope.PACK else 175,
        timer_raw=2000, mcu_run_age_s=0.5,
        mcu_voltage_age_s=0.4,
        fast_refresh_enabled=True, fast_refresh_age_s=2.0,
        original_evidence_reference="fake:independent:source",
    )
    defaults.update(changes)
    return ManagedCCReadback(**defaults)


@pytest.mark.parametrize("scope,expected",[
    (Scope.PACK, dict(centiamp=360, cutoff_centivolt=1050,
                      max_seconds=72000, scope=0)),
    (Scope.CELL, dict(centiamp=360, cutoff_centivolt=175,
                      max_seconds=72000, scope=1)),
])
def test_c20_pack_and_one_cell_translate_to_same_3_6_A_0_18_action(scope,expected):
    build,client,port=make(scope=scope)
    provider=build()
    provider.supply_original_readback(readback(scope=scope))
    asyncio.run(port._guard_owner_lock.run(
        lambda: provider.dispatch(Request.BW_ON),
    ))
    assert port._guard_owner_lock.calls==1
    assert client.execute_service.await_count==1
    service,data=client.execute_service.call_args.args
    assert service.name=="start_cc_managed"
    assert data==expected
    with pytest.raises(RuntimeError):
        asyncio.run(provider.dispatch(Request.BW_ON))
    assert client.execute_service.await_count==1
    asyncio.run(port._guard_owner_lock.run(
        lambda: provider.dispatch(Request.BW_OFF),
    ))
    assert client.execute_service.call_args.args[0].name=="stop_cc_managed"


def test_current_2_6_V_charging_cell_never_accepted_as_12V_pack_source():
    build,client,_=make(scope=Scope.PACK)
    provider=build()
    provider.supply_original_readback(readback(source_voltage_v=2.60))
    with pytest.raises(RuntimeError):
        asyncio.run(provider.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()


@pytest.mark.parametrize("invalid",[
    dict(source_monotonic_s=monotonic()-100),
    dict(mcu_voltage_age_s=5.0),
    dict(mcu_run_age_s=5.0),
    dict(fast_refresh_enabled=False),
    dict(fast_refresh_age_s=200.0),
    dict(rd_off_proven=False),
    dict(charge_path_nonconducting_proven=False),
    dict(run_off_proven=False),
    dict(mode_cc=False),
    dict(setpoint_centiamps=100),
    dict(cutoff_centivolts=1200),
    dict(timer_raw=0),
    dict(measured_load_current_a=0.2),
    dict(native_connection_generation="reconnected"),
])
def test_stale_foreign_or_unreviewed_physical_readback_rejects_start(invalid):
    build,client,_=make()
    provider=build()
    provider.supply_original_readback(readback(**invalid))
    with pytest.raises(RuntimeError):
        asyncio.run(provider.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()


def test_manual_and_unaccepted_owner_are_never_given_0_18_provider():
    for kwargs in (dict(manual=True),dict(accepted=False)):
        build,client,_=make(**kwargs)
        with pytest.raises(ValueError):
            build()
        client.execute_service.assert_not_awaited()


def test_missing_installed_0_18_service_has_no_dp104_fallback():
    build,client,_=make(services=False)
    provider=build()
    provider.supply_original_readback(readback())
    with pytest.raises(RuntimeError, match="candidate_0_18"):
        asyncio.run(provider.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()
    with pytest.raises(RuntimeError):
        asyncio.run(provider.dispatch(Request.BW_ON))


def test_targeting_RD_or_XH_from_BW_provider_rejected():
    build,client,_=make()
    provider=build()
    for request in (Request.RD_ON,Request.RD_OFF,Request.OPEN_PATH,
                    Request.CLOSE_PATH,Request.STOP_ALL):
        with pytest.raises(ValueError):
            asyncio.run(provider.dispatch(request))
    client.execute_service.assert_not_awaited()


def test_lease_renewal_refused_without_qualified_D18_tick():
    build,client,port=make()
    provider=build()
    provider.supply_original_readback(readback())
    assert asyncio.run(provider.renew_under_original_lock(tick=None)) is False
    asyncio.run(provider.dispatch(Request.BW_ON))
    assert asyncio.run(provider.renew_under_original_lock(tick=None)) is False
    assert client.execute_service.await_count==1
    asyncio.run(provider.dispatch(Request.BW_OFF))
    assert asyncio.run(provider.renew_under_original_lock(tick=None)) is False
    assert client.execute_service.await_count==2



def test_original_qualified_D18_tick_can_renew_local_30_s_lease():
    """Only original D18 observed load, never cached RUN or arbitrary timer."""
    from unittest.mock import patch
    from application.bw600_existing_discharge_tick import (
        advance_existing_bw600_discharge,
    )
    from runtime.discharge.offline_monitor import DischargeAttempt
    from runtime.discharge.bw600_candidate_reader import (
        BW600CandidateReader, CandidateTransport,
    )
    from tests.test_d18_discharge_offline import program
    from tests.test_d19_bw600_observer_and_interlock import witness
    from tests.test_d32_bw600_existing_discharge_tick import (
        OriginalDischargeFromWireTests,
    )
    build,client,port=make()
    provider=build()
    provider.supply_original_readback(readback())
    asyncio.run(provider.dispatch(Request.BW_ON))
    provider_source=OriginalDischargeFromWireTests()
    reader=BW600CandidateReader(CandidateTransport.WIFI,"synthetic:fx001")
    attempt=DischargeAttempt("D18:managed",program(),0.)
    ext=replace(
        witness(time_s=0.,seq=0),
        independent_kelvin_v=12.6,
        actual_adc_conversion_reference="synthetic:ADC:1",
    )
    tick=advance_existing_bw600_discharge(
        attempt,reader=reader,
        wire_live=provider_source._wire(CandidateTransport.WIFI,12.6),
        wire_settings=provider_source._settings(CandidateTransport.WIFI),
        physical=ext,previous_physical=None,
    )
    assert not tick.decision.request_off
    assert tick.attempt.qualified_coverage
    with patch("integrations.bw600_cc.native_managed_dispatch.monotonic",
               return_value=1.0):
        assert asyncio.run(
            provider.renew_under_original_lock(tick=tick)
        ) is True
    assert port._guard_owner_lock.calls==1
    assert client.execute_service.await_count==2
    assert client.execute_service.call_args.args[0].name=="renew_cc_managed"
    assert client.execute_service.call_args.args[1]=={}
    asyncio.run(provider.dispatch(Request.BW_OFF))
    with patch("integrations.bw600_cc.native_managed_dispatch.monotonic",
               return_value=1.2):
        assert asyncio.run(
            provider.renew_under_original_lock(tick=tick)
        ) is False
    assert client.execute_service.await_count==3



def test_full_c20_0_18_candidate_end_to_end_original_d18_control_route():
    """One existing guard; C20 3.6A API START -> D18 loss -> API OFF."""
    from application.bw600_cc_cycle import CycleStage
    from tests.test_bw600_cc_cycle import make_cycle, kwargs
    from runtime.discharge.cc_profiles import (
        BatteryCCSource, CCSelection, ProfileKind, Scope, resolve_cc,
    )
    from runtime.discharge.cdc_interlock import OutputState
    cycle,port,owner=make_cycle()
    owner.physical_acceptance_proven=True  # synthetic rig ONLY
    profile=resolve_cc(
        BatteryCCSource("leoch72",72,6,12,"reviewed-C20:72Ah"),
        CCSelection(Scope.PACK,ProfileKind.STANDARD),
    )
    client=SimpleNamespace(execute_service=AsyncMock())
    adapter=ExistingOwnerManagedCCDispatch(
        client=client,
        services=[SimpleNamespace(name=name) for name in (
            "start_cc_managed", "renew_cc_managed","stop_cc_managed",
        )],
        ownership=cycle.ownership,
        session_id=cycle.attempt.session_id,
        device_reference=cycle.device_reference,
        native_generation=cycle.ownership.binding.native_generation,
        accepted_owner=owner,port=port,
        settings=ManagedCCSettings(profile,72000,BW600Assembly(1,'verified:synthetic:Host0')),
    )
    adapter.supply_original_readback(readback())
    args=kwargs()
    args["dispatch"]=adapter.dispatch
    started=asyncio.run(cycle.advance_start(**args))
    assert started.request is Request.BW_ON
    assert started.stage is CycleStage.START_REQUESTED
    assert client.execute_service.call_args.args[1] == dict(
        centiamp=360, cutoff_centivolt=1050, max_seconds=72000, scope=0,
    )
    assert port._guard_owner_lock.calls==1
    cycle.expire()
    assert cycle.stage is CycleStage.STOP_REQUESTED
    stop_args=kwargs(bw=OutputState.ON)
    stop_args.pop("before_bw_on")
    stop_args["dispatch"]=adapter.dispatch
    stopped=asyncio.run(cycle.advance_stop(**stop_args))
    assert stopped.request is Request.BW_OFF
    assert stopped.off_proven is False
    assert client.execute_service.call_args.args[0].name=="stop_cc_managed"
    assert client.execute_service.await_count==2
    assert port._guard_owner_lock.calls==2



@pytest.mark.parametrize("modules,amps,voltage,allowed", [
    (1, 30, 2.60, True),     # 30 A / 78 W: host is NOT a 5 A discharger
    (1, 11, 12.8, True),     # 140.8 W fits 150 W single host
    (1, 12, 12.8, False),    # 153.6 W exceeds real 150 W host
    (1, 31, 2.60, False),    # physically specified single-host 30 A
    (4, 40, 12.8, True),     # 512 W fits 4 power boards
    (4, 50, 12.0, True),     # rated upper boundary; wiring proof separately
    (4, 50, 12.8, False),    # 640 W exceeds real 600 W assembly
])
def test_physically_derived_power_envelope_not_fabricated_5A_60W(
    modules, amps, voltage, allowed,
):
    assembly=BW600Assembly(modules, f"physical:reviewed:module-count-{modules}")
    assert assembly.admits_requested_electrical_envelope(
        current_a=amps, voltage_v=voltage,
    ) is allowed


def test_host0_full_30_amp_cell_profile_is_representable_in_native_mcu_units():
    source=BatteryCCSource("battery_72", 72, 6, 12, "model:C20")
    selection=CCSelection(Scope.CELL,ProfileKind.CUSTOM,30.0,1.75)
    resolved=resolve_cc(source,selection)
    settings=ManagedCCSettings(
        resolved,72000,BW600Assembly(1,"physical:host-150W"),
    )
    assert settings.service_params() == dict(
        centiamp=3000,cutoff_centivolt=175,max_seconds=72000,scope=1,
    )


def test_power_assembly_count_and_evidence_cannot_be_guessed_from_bw600_name():
    with pytest.raises(ValueError):
        BW600Assembly(4,"provisional:150W")
    with pytest.raises(ValueError):
        BW600Assembly(0,"physical:invalid")
    with pytest.raises(ValueError):
        BW600Assembly(5,"physical:invalid")
