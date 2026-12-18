"""Positive original-owner config: full hardware current before START, no retries.

All MCU snapshots and Native service calls here are synthetic. None are sent
to the charging battery or real BW600 device.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from integrations.bw600_cc.native_managed_setup import (
    mcu_timer_ticks, prepare_cc_under_original_owner,
)
from runtime.discharge.cdc_interlock import Request
from tests.test_bw600_native_managed_dispatch import make, readback


class SimulatedMCU:
    def __init__(self, *, current=100, cutoff=1200, timer=1,
                 refresh=False, mode=False):
        self.state = readback(
            setpoint_centiamps=current, cutoff_centivolts=cutoff,
            timer_raw=timer, fast_refresh_enabled=refresh, mode_cc=mode,
            original_evidence_reference="original:1",
        )
        self.calls = []
        self.sequence = 1
        self.change_to_manual_after_first = False
        self.suppress_new_sequence = False

    async def execute(self, service, values):
        assert service.name == "configure_uart_dp"
        self.calls.append(dict(values))
        dp, raw = values["dp"], values["raw"]
        changes = {
            108: dict(mode_cc=raw == 0),
            109: dict(setpoint_centiamps=raw),
            112: dict(cutoff_centivolts=raw),
            110: dict(timer_raw=raw),
            122: dict(fast_refresh_enabled=bool(raw)),
        }
        assert dp in changes
        self.sequence += 1
        update = changes[dp]
        if self.change_to_manual_after_first:
            update = dict(update, run_off_proven=False)
        self.state = replace(
            self.state,
            **update,
            source_monotonic_s=monotonic(),
            original_evidence_reference=f"original:{self.sequence}",
        )

    async def read(self):
        return self.state


def create_provider(*, current=3.6, scope="PACK"):
    from runtime.discharge.cc_profiles import (
        BatteryCCSource, CCSelection, ProfileKind, Scope, resolve_cc,
    )
    from runtime.discharge.bw600_capability import BW600Assembly
    from integrations.bw600_cc.native_managed_dispatch import (
        ExistingOwnerManagedCCDispatch, ManagedCCSettings,
    )
    from runtime.discharge.cc_operation_ownership import (
        LoadOwnership, ManagedLoadBinding,
    )
    pack_or_cell = Scope(scope)
    reviewed = resolve_cc(
        BatteryCCSource("leoch72", 72, 6, 12, "model:C20:verified"),
        CCSelection(pack_or_cell, ProfileKind.CUSTOM,
                    current, 10.5 if pack_or_cell is Scope.PACK else 1.75),
    )
    class OwnerGuard:
        def __init__(self):self.calls=0
        async def run(self, fn):
            self.calls += 1
            return await fn()
    port = SimpleNamespace(_guard_owner_lock=OwnerGuard())
    owner = SimpleNamespace(port=port, physical_acceptance_proven=True)
    client = SimpleNamespace(execute_service=AsyncMock())
    binding = ManagedLoadBinding(
        "D18:managed", "BW600:one", "port:original",
        "accepted:start", "native:epoch",
    )
    provider = ExistingOwnerManagedCCDispatch(
        client=client,
        services=[SimpleNamespace(name=name) for name in (
            "configure_uart_dp","start_cc_managed","stop_cc_managed",
            "renew_cc_managed",
        )],
        ownership=LoadOwnership.managed(binding),
        session_id=binding.session_id,
        device_reference=binding.device_reference,
        native_generation=binding.native_generation,
        accepted_owner=owner, port=port,
        settings=ManagedCCSettings(reviewed,72000,
                                   BW600Assembly(1,"physical:Host150W")),
    )
    return provider,port,client


def test_full_3_6A_20h_cc_settings_before_original_BW_ON():
    provider, port, client = create_provider()
    mcu = SimulatedMCU()
    client.execute_service.side_effect = mcu.execute
    receipt = asyncio.run(
        prepare_cc_under_original_owner(provider=provider,
                                        read_original=mcu.read))
    assert receipt.current_centiamps == 360
    assert receipt.cutoff_centivolts == 1050
    assert receipt.timer_ticks == 2000  # actual MCU 0.01 h/tick
    assert receipt.writes == (108,109,112,110,122)
    assert mcu.calls == [
        dict(dp=108,raw=0),dict(dp=109,raw=360),
        dict(dp=112,raw=1050),dict(dp=110,raw=2000),
        dict(dp=122,raw=1),
    ]
    assert port._guard_owner_lock.calls == 1
    assert provider._admitted_start()
    client.execute_service.side_effect = None
    asyncio.run(provider.dispatch(Request.BW_ON))
    assert client.execute_service.call_args.args[0].name == "start_cc_managed"
    assert client.execute_service.call_args.args[1] == dict(
        centiamp=360,cutoff_centivolt=1050,max_seconds=72000,scope=0,
    )


def test_idempotent_correct_settings_generate_zero_writes():
    provider,port,client=create_provider()
    mcu=SimulatedMCU(current=360,cutoff=1050,timer=2000,
                     mode=True,refresh=True)
    receipt=asyncio.run(prepare_cc_under_original_owner(
        provider=provider,read_original=mcu.read))
    assert receipt.writes == ()
    client.execute_service.assert_not_awaited()


def test_manual_panel_run_after_first_write_aborts_remaining_configuration():
    provider,port,client=create_provider()
    mcu=SimulatedMCU()
    mcu.change_to_manual_after_first=True
    client.execute_service.side_effect=mcu.execute
    with pytest.raises(RuntimeError,match="MCU_OFF_or_owner_changed"):
        asyncio.run(prepare_cc_under_original_owner(
            provider=provider,read_original=mcu.read))
    assert mcu.calls == [dict(dp=108,raw=0)]
    with pytest.raises(RuntimeError,match="configuration_not_qualified"):
        asyncio.run(provider.dispatch(Request.BW_ON))
    assert len(mcu.calls)==1
    # Crucially never try 'STOP' on the user's manual RUN.
    assert not any(c.get("dp")==104 for c in mcu.calls)


def test_native_ack_without_updated_MCU_frame_is_not_configuration_proof():
    provider,port,client=create_provider()
    mcu=SimulatedMCU()
    async def ack_without_frame(service,values):
        mcu.calls.append(dict(values))
    client.execute_service.side_effect=ack_without_frame
    with pytest.raises(RuntimeError,match="not_freshly_reported"):
        asyncio.run(prepare_cc_under_original_owner(
            provider=provider,read_original=mcu.read))
    assert len(mcu.calls)==1
    with pytest.raises(RuntimeError,match="uncertain_configuration"):
        asyncio.run(prepare_cc_under_original_owner(
            provider=provider,read_original=mcu.read))


@pytest.mark.parametrize("seconds,ticks",[
    (1,1),(35,1),(36,1),(37,2),
    (72000,2000),(9959*36,9959),
])
def test_mcu_real_centihour_timer_quantization(seconds,ticks):
    assert mcu_timer_ticks(seconds)==ticks


@pytest.mark.parametrize("seconds",[0,9959*36+1,720000,1.3,True])
def test_outside_MCU_timer_is_not_silently_truncated(seconds):
    with pytest.raises(ValueError):
        mcu_timer_ticks(seconds)



def test_full_30_amp_150W_host_one_cell_configuration_has_no_5A_cap():
    """Only software simulation; physical low-voltage current still unproven."""
    provider, port, client = create_provider(current=30.0, scope="CELL")
    mcu = SimulatedMCU()
    mcu.state = replace(mcu.state,source_voltage_v=2.6)
    client.execute_service.side_effect=mcu.execute
    receipt = asyncio.run(
        prepare_cc_under_original_owner(provider=provider,
                                        read_original=mcu.read))
    assert receipt.current_centiamps == 3000
    assert receipt.cutoff_centivolts == 175
    assert dict(dp=109,raw=3000) in mcu.calls
    assert dict(dp=112,raw=175) in mcu.calls
    assert provider._admitted_start()
    client.execute_service.side_effect=None
    asyncio.run(provider.dispatch(Request.BW_ON))
    assert client.execute_service.call_args.args[1] == dict(
        centiamp=3000,cutoff_centivolt=175,
        max_seconds=72000,scope=1,
    )


def test_stale_original_owner_before_first_write_never_touches_manual_panel():
    provider, port, client=create_provider()
    mcu=SimulatedMCU()
    mcu.state=replace(mcu.state,run_off_proven=False)
    client.execute_service.side_effect=mcu.execute
    with pytest.raises(RuntimeError,match="owner_or_MCU_OFF"):
        asyncio.run(prepare_cc_under_original_owner(
            provider=provider,read_original=mcu.read))
    assert mcu.calls == []
    client.execute_service.assert_not_awaited()


def test_start_rejects_mcu_timer_drift_even_if_all_other_settings_match():
    provider,port,client=create_provider()
    provider.supply_original_readback(readback(timer_raw=1999))
    with pytest.raises(RuntimeError,match="preflight"):
        asyncio.run(provider.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()



def test_single_original_start_intent_configures_then_sends_real_30A_API_shape():
    """Positive synthetic D18 path: 30A CELL settings and one physical BW_ON.

    All calls target fake Native. The real BW600 is still measuring a
    charging cell and receives ZERO commands.
    """
    from application.bw600_cc_cycle import CycleStage
    from tests.test_bw600_cc_cycle import make_cycle, kwargs
    from runtime.discharge.cc_profiles import (
        BatteryCCSource,CCSelection,ProfileKind,Scope,resolve_cc,
    )
    from runtime.discharge.cc_operation_ownership import LoadOwnership
    from runtime.discharge.bw600_capability import BW600Assembly
    from integrations.bw600_cc.native_managed_dispatch import (
        ExistingOwnerManagedCCDispatch, ManagedCCSettings,
    )
    cycle,port,owner=make_cycle()
    owner.physical_acceptance_proven=True  # simulation ONLY
    profile=resolve_cc(
        BatteryCCSource("leoch72",72,6,12,"verified:C20"),
        CCSelection(Scope.CELL,ProfileKind.CUSTOM,30.0,1.75),
    )
    mcu=SimulatedMCU()
    mcu.state=replace(mcu.state,source_voltage_v=2.6)
    calls=[]
    async def native(service,values):
        calls.append((service.name,dict(values)))
        if service.name == "configure_uart_dp":
            await mcu.execute(service,values)
    client=SimpleNamespace(execute_service=AsyncMock(side_effect=native))
    provider=ExistingOwnerManagedCCDispatch(
        client=client,
        services=[SimpleNamespace(name=name) for name in (
            "configure_uart_dp","start_cc_managed","stop_cc_managed",
        )],
        ownership=cycle.ownership,
        session_id=cycle.attempt.session_id,
        device_reference=cycle.device_reference,
        native_generation=cycle.ownership.binding.native_generation,
        accepted_owner=owner,port=port,
        settings=ManagedCCSettings(
            profile,72000,BW600Assembly(1,"synthetic:Host150W"),
        ),
    )
    a=kwargs()
    result=asyncio.run(cycle.advance_prepared_start(
        provider=provider,read_original=mcu.read,
        read_facts=a["read_facts"],
        pending_switch=a["pending_switch"],
        before_bw_on=a["before_bw_on"],
    ))
    assert result.request is Request.BW_ON
    assert cycle.stage is CycleStage.START_REQUESTED
    assert [name for name,_ in calls]==[
        "configure_uart_dp","configure_uart_dp","configure_uart_dp",
        "configure_uart_dp","configure_uart_dp","start_cc_managed",
    ]
    assert calls[-1]==("start_cc_managed",dict(
        centiamp=3000,cutoff_centivolt=175,
        max_seconds=72000,scope=1,
    ))
    result2=asyncio.run(cycle.advance_prepared_start(
        provider=provider,read_original=mcu.read,
        read_facts=a["read_facts"],
        pending_switch=a["pending_switch"],
        before_bw_on=a["before_bw_on"],
    ))
    assert result2.request is Request.HOLD
    assert len(calls)==6


def test_single_start_intent_stops_before_BW_ON_when_panel_takes_over():
    from application.bw600_cc_cycle import CycleStage
    from tests.test_bw600_cc_cycle import make_cycle, kwargs
    from runtime.discharge.cc_profiles import (
        BatteryCCSource,CCSelection,ProfileKind,Scope,resolve_cc,
    )
    from runtime.discharge.bw600_capability import BW600Assembly
    from integrations.bw600_cc.native_managed_dispatch import (
        ExistingOwnerManagedCCDispatch, ManagedCCSettings,
    )
    cycle,port,owner=make_cycle()
    owner.physical_acceptance_proven=True  # simulation ONLY
    p=resolve_cc(BatteryCCSource("leoch72",72,6,12,"reviewed:C20"),
                 CCSelection(Scope.PACK,ProfileKind.STANDARD))
    mcu=SimulatedMCU()
    mcu.change_to_manual_after_first=True
    client=SimpleNamespace(execute_service=AsyncMock(side_effect=mcu.execute))
    provider=ExistingOwnerManagedCCDispatch(
        client=client,
        services=[SimpleNamespace(name=name) for name in (
            "configure_uart_dp","start_cc_managed",
        )],
        ownership=cycle.ownership,
        session_id=cycle.attempt.session_id,
        device_reference=cycle.device_reference,
        native_generation=cycle.ownership.binding.native_generation,
        accepted_owner=owner,port=port,
        settings=ManagedCCSettings(
            p,72000,BW600Assembly(1,"synthetic:Host150W"),
        ),
    )
    a=kwargs()
    with pytest.raises(RuntimeError,match="MCU_OFF_or_owner_changed"):
        asyncio.run(cycle.advance_prepared_start(
            provider=provider,read_original=mcu.read,
            read_facts=a["read_facts"],
            pending_switch=a["pending_switch"],
            before_bw_on=a["before_bw_on"],
        ))
    assert cycle.stage is CycleStage.READY
    assert mcu.calls == [dict(dp=108,raw=0)]
    # No START and NO forced stop of a manual panel RUN.
    assert client.execute_service.await_count==1
