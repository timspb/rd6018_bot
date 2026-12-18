"""Synthetic positive CC path via original D18/ExecutionPort lock."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from application.bw600_cc_cycle import BW600ManagedCCCycle, CycleStage
from runtime.discharge.cc_operation_ownership import LoadOwnership, ManagedLoadBinding
from runtime.discharge.cdc_interlock import InterlockFacts, OutputState, ChargePath, Request
from runtime.discharge.offline_monitor import DischargeAttempt
from tests.test_d18_discharge_offline import program


class ExistingLock:
    def __init__(self):
        self.calls = 0

    async def run(self, fn):
        self.calls += 1
        return await fn()


def make_cycle():
    lock = ExistingLock()
    port = SimpleNamespace(_guard_owner_lock=lock)
    owner = SimpleNamespace(port=port, physical_acceptance_proven=False)
    binding = ManagedLoadBinding(
        "original-D18-session", "synthetic:fx", "port:same",
        "accepted-original-D18-start", "native:epoch",
    )
    cycle = BW600ManagedCCCycle(
        attempt=DischargeAttempt("original-D18-session", program(), 0.),
        device_reference="synthetic:fx",
        ownership=LoadOwnership.managed(binding),
        port=port, owner=owner,
    )
    return cycle, port, owner


def fake_facts(*, bw=OutputState.OFF):
    return InterlockFacts(
        rd=OutputState.OFF, bw=bw,
        path=ChargePath.OPEN, fresh=True, safety_ok=True,
        admitted=True, independent_switch_control=True,
        nonconducting=True,
    )


def kwargs(*, bw=OutputState.OFF):
    return dict(
        read_facts=AsyncMock(return_value=fake_facts(bw=bw)),
        dispatch=AsyncMock(),
        pending_switch=lambda: False,
        before_bw_on=AsyncMock(return_value=True),
    )


def test_accepted_managed_cycle_sends_exactly_one_BW_ON_then_original_stop():
    cycle, port, owner = make_cycle()
    source = kwargs()
    first = asyncio.run(cycle.advance_start(**source))
    assert first.request is Request.BW_ON
    assert first.stage is CycleStage.START_REQUESTED
    assert not first.off_proven
    source["dispatch"].assert_awaited_once_with(Request.BW_ON)
    assert port._guard_owner_lock.calls == 1
    repeated = asyncio.run(cycle.advance_start(**source))
    assert repeated.request is Request.HOLD
    source["dispatch"].assert_awaited_once()

    # Missing D18 qualified measurement -> original sticky STOP request,
    # even if the device's cached RUN happens to be false.
    lost = cycle.expire()
    assert lost.request_off
    assert cycle.stage is CycleStage.STOP_REQUESTED
    stop = kwargs(bw=OutputState.ON)
    stop.pop("before_bw_on")
    stopped = asyncio.run(cycle.advance_stop(**stop))
    assert stopped.request is Request.BW_OFF
    assert stopped.stop_requested
    assert not stopped.off_proven
    stop["dispatch"].assert_awaited_once_with(Request.BW_OFF)


def test_failed_original_start_never_automatically_replays_BW_ON():
    cycle, _, _ = make_cycle()
    args = kwargs()
    args["dispatch"] = AsyncMock(side_effect=TimeoutError("uncertain command"))
    with pytest.raises(TimeoutError):
        asyncio.run(cycle.advance_start(**args))
    assert cycle.stage is CycleStage.STOP_REQUESTED
    assert asyncio.run(cycle.advance_start(**kwargs())).request is Request.HOLD
    args["dispatch"].assert_awaited_once_with(Request.BW_ON)


def test_no_start_without_owner_or_before_bw_on_admission():
    cycle, port, _ = make_cycle()
    args = kwargs()
    args["before_bw_on"] = AsyncMock(return_value=False)
    response = asyncio.run(cycle.advance_start(**args))
    assert response.request is Request.HOLD
    assert cycle.stage is CycleStage.READY
    args["dispatch"].assert_not_awaited()
    args["before_bw_on"].assert_awaited_once()
    with pytest.raises(ValueError):
        asyncio.run(cycle.advance_start(**{**args, "before_bw_on": None}))
    with pytest.raises(RuntimeError):
        cycle.expire()


def test_manual_run_cannot_be_adopted_as_managed_D18_attempt():
    cycle, port, owner = make_cycle()
    with pytest.raises(ValueError):
        BW600ManagedCCCycle(
            attempt=cycle.attempt, device_reference="synthetic:fx",
            ownership=LoadOwnership.manual(), port=port, owner=owner,
        )


def test_no_fabricated_successful_terminal_from_fresh_MCUs_run_off():
    cycle, port, owner = make_cycle()
    args = kwargs()
    asyncio.run(cycle.advance_start(**args))
    cycle.expire()
    with pytest.raises(ValueError):
        cycle.accept_original_terminal(
            SimpleNamespace(tick=None), stage_id="D18", visit=1,
            reviewed_program=cycle.attempt.program,
        )


def test_native_callbacks_not_credited_as_Q_without_D18_physical_witness():
    cycle, _, _ = make_cycle()
    asyncio.run(cycle.advance_start(**kwargs()))
    from tests.test_bw600_native_cc_bridge import replay_rows
    for row in replay_rows():
        result = cycle.observe_native(
            entity=row["entity"], value=row["raw"],
            received_s=row["received_s"],
        )
        if result.native_pair_received:
            break
    assert cycle.stage is CycleStage.STOP_REQUESTED
    assert cycle.attempt.observed_ah == 0
    assert result.request_off



def test_full_synthetic_D18_CC_path_closes_only_on_independent_original_terminal():
    """Positive START -> three qualified CC samples -> endpoint -> OFF terminal.

    Synthetic rig and physical witness, no actual BW600 hardware command.
    """
    from dataclasses import replace
    from application.bw600_existing_discharge_tick import (
        advance_existing_bw600_discharge,
    )
    from application.research_discharge_handoff import D18PairedTerminal
    from runtime.discharge.bw600_candidate_reader import (
        BW600CandidateReader, CandidateTransport,
    )
    from tests.test_d19_bw600_observer_and_interlock import witness
    from tests.test_d32_bw600_existing_discharge_tick import (
        OriginalDischargeFromWireTests,
    )
    cycle, port, owner = make_cycle()
    on = asyncio.run(cycle.advance_start(**kwargs()))
    assert on.request is Request.BW_ON
    reader = BW600CandidateReader(CandidateTransport.WIFI, "synthetic:fx001")
    source = OriginalDischargeFromWireTests()
    previous = None
    for sequence, (when, voltage) in enumerate((
        (0.0, 12.6), (10.0, 12.0), (20.0, 10.8),
    )):
        external = replace(
            witness(time_s=when, seq=sequence),
            independent_kelvin_v=voltage,
            actual_adc_conversion_reference=f"synthetic:adc:{sequence}",
        )
        tick = advance_existing_bw600_discharge(
            cycle.attempt,
            reader=reader,
            wire_live=source._wire(CandidateTransport.WIFI, voltage),
            wire_settings=source._settings(CandidateTransport.WIFI),
            physical=external, previous_physical=previous,
        )
        cycle.accept_original_tick(tick)
        previous = external

    assert cycle.stage is CycleStage.STOP_REQUESTED
    assert cycle.attempt.sample_count == 3
    assert cycle.attempt.observed_ah > 0
    assert cycle.attempt.observed_wh > 0
    assert tick.decision.request_off

    stop = kwargs(bw=OutputState.ON)
    stop.pop("before_bw_on")
    action = asyncio.run(cycle.advance_stop(**stop))
    assert action.request is Request.BW_OFF
    assert not action.off_proven

    owner.physical_acceptance_proven = True  # synthetic acceptance only
    terminal = D18PairedTerminal(
        session_id=cycle.attempt.session_id,
        stage_id="capacity", visit=1, tick=tick,
        final_facts=InterlockFacts(
            rd=OutputState.OFF, bw=OutputState.OFF,
            path=ChargePath.OPEN, fresh=True, safety_ok=True,
            nonconducting=True,
        ),
        rd_off_reference="synthetic:RD_OFF",
        bw_off_reference="synthetic:BW_OFF",
        physical_load_off_reference="synthetic:LOAD_OFF",
        through_off_exposure_reference="synthetic:EXPOSURE",
        review_reference="synthetic:REVIEW",
    )
    assert cycle.accept_original_terminal(
        terminal, stage_id="capacity", visit=1,
        reviewed_program=cycle.attempt.program,
    ).off_proven is True
    assert cycle.stage is CycleStage.FINALIZED
    with pytest.raises(RuntimeError):
        cycle.expire()


def test_original_d18_attempt_replay_cannot_overwrite_session():
    from dataclasses import replace
    from runtime.discharge.offline_monitor import observe_discharge
    cycle, port, _ = make_cycle()
    asyncio.run(cycle.advance_start(**kwargs()))
    tick = observe_discharge(cycle.attempt, None)
    with pytest.raises(ValueError):
        cycle.accept_original_tick(replace(
            tick, attempt=replace(tick.attempt, session_id="OTHER_SESSION"),
        ))



def test_synthetic_original_execution_port_to_installed_native_trial_services():
    """Positive real API shape: one guard lock → one BW ON → one BW OFF."""
    from integrations.bw600_cc.native_trial_dispatch import (
        ExistingOwnerNativeTrialDispatch, TrialReadback,
    )
    cycle, port, owner = make_cycle()
    owner.physical_acceptance_proven = True  # synthetic acceptance only
    client = SimpleNamespace(execute_service=AsyncMock())
    adapter = ExistingOwnerNativeTrialDispatch(
        client=client,
        services=[SimpleNamespace(name="start_cc_trial"),
                  SimpleNamespace(name="stop_cc_trial")],
        ownership=cycle.ownership,
        session_id=cycle.attempt.session_id,
        device_reference=cycle.device_reference,
        native_generation=cycle.ownership.binding.native_generation,
        accepted_owner=owner, port=port, centiamps=50,
    )
    adapter.supply_original_readback(TrialReadback(
        source_voltage_v=12.8, current_a=0.0, run_off=True,
        rd_off_proven=True, path_nonconducting_proven=True,
        mode_cc=True, setpoint_centiamps=50,
        cutoff_centivolts=1200, timer_raw=1, mcu_report_age_s=0.4,
        source_reference="synthetic:owner-native-callback:1",
    ))
    start_kwargs = kwargs()
    start_kwargs["dispatch"] = adapter.dispatch
    action = asyncio.run(cycle.advance_start(**start_kwargs))
    assert action.request is Request.BW_ON
    assert port._guard_owner_lock.calls == 1
    assert client.execute_service.await_count == 1
    assert client.execute_service.call_args.args[0].name == "start_cc_trial"

    # Existing D18 is the sole monitor; a failed telemetry deadline yields
    # STOP request, but not fabricated independent physical OFF evidence.
    cycle.expire()
    stop_kwargs = kwargs(bw=OutputState.ON)
    stop_kwargs.pop("before_bw_on")
    stop_kwargs["dispatch"] = adapter.dispatch
    stop = asyncio.run(cycle.advance_stop(**stop_kwargs))
    assert stop.request is Request.BW_OFF
    assert stop.off_proven is False
    assert port._guard_owner_lock.calls == 2
    assert client.execute_service.await_count == 2
    assert client.execute_service.call_args.args[0].name == "stop_cc_trial"
    assert asyncio.run(cycle.advance_start(**start_kwargs)).request is Request.HOLD
    assert client.execute_service.await_count == 2
