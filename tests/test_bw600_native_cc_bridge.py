"""Native-to-D18 bridge uses original attempt; no extra worker or writer."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from application.bw600_native_cc_bridge import BW600NativeCCBridge
from runtime.discharge.offline_monitor import DischargeAttempt
from runtime.discharge.stop_policy import Reason
from tests.test_d18_discharge_offline import program


FIXTURE = Path(__file__).parent / "fixtures" / "bw600_fx_native_off_frames.json"


def sample_attempt():
    return DischargeAttempt("native-cc-existing-attempt", program(), 0.)


def test_partial_callbacks_do_not_fake_missing_sample_or_on():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    row = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    step = bridge.step(
        entity=row["entity"], value=row["raw"], received_s=row["received_s"],
    )
    assert step.native_pair_received is False
    assert step.request_off is False
    assert step.start_authorized is False
    assert bridge.attempt.observed_ah == 0


def test_replay_without_independent_physical_witness_latches_stop():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    seen = []
    for row in rows:
        result = bridge.step(
            entity=row["entity"], value=row["raw"],
            received_s=row["received_s"],
        )
        if result.native_pair_received:
            seen.append(result)
            break
    assert seen
    assert seen[0].request_off
    assert seen[0].tick.decision.reason is Reason.DATA
    assert bridge.attempt.observed_ah == 0
    assert bridge.attempt.observed_wh == 0
    assert bridge.expire_unobserved().request_off


def test_unobserved_deadline_fails_closed_and_stop_is_original_owner_only():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    port = object()
    owner = SimpleNamespace(port=port, stop=AsyncMock(return_value=None))
    assert asyncio.run(
        bridge.request_original_stop(owner=owner, port=port)
    ) is False
    owner.stop.assert_not_awaited()
    result = bridge.expire_unobserved()
    assert result.request_off
    assert result.tick.decision.reason is Reason.DATA
    assert asyncio.run(
        bridge.request_original_stop(owner=owner, port=port)
    ) is False
    owner.stop.assert_awaited_once()


def test_malformed_frame_requests_original_D18_stop():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    result = bridge.step(
        entity="MCU Live Frame", value="bad-payload", received_s=10.,
    )
    assert result.request_off
    assert result.tick.decision.reason is Reason.DATA
    assert result.start_authorized is False



def test_original_D18_tick_flows_into_existing_journal_not_CC_parallel_store():
    from runtime.discharge.cc_d18_journal import record_d18_cc_tick
    from runtime.journal.recorder import InMemoryJournalRecorder
    from runtime.journal.models import JournalEventType
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    tick = bridge.expire_unobserved().tick
    journal = InMemoryJournalRecorder()
    entry = record_d18_cc_tick(journal, tick, timestamp_s=1730000000.)
    assert entry.event_type is JournalEventType.EVIDENCE
    assert entry.details["session_id"] == tick.attempt.session_id
    assert entry.details["physical_off_proven"] is False
    assert entry.details["stop_requested"] is True
    assert journal.tail(1) == (entry,)


def test_native_bridge_rejects_bad_receipt_time_without_advancing_attempt():
    import pytest
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    row = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    with pytest.raises(ValueError):
        bridge.step(entity=row["entity"], value=row["raw"], received_s=float("nan"))
    assert bridge.attempt.stopped is False



def test_cancel_before_second_native_frame_requests_stop_immediately():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    row = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    result = bridge.step(
        entity=row["entity"], value=row["raw"],
        received_s=row["received_s"], cancel=True,
    )
    assert result.request_off is True
    assert bridge.attempt.stopped is True
    assert bridge.attempt.observed_ah == 0
