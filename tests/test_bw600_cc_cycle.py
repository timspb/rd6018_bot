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
