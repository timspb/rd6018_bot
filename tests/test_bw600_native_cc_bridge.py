"""Native-to-D18 bridge: panel operation stays autonomous."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from application.bw600_native_cc_bridge import BW600NativeCCBridge
from runtime.discharge.cc_operation_ownership import (
    LoadAuthority, LoadOwnership, ManagedLoadBinding,
)
from runtime.discharge.offline_monitor import DischargeAttempt
from runtime.discharge.stop_policy import Reason
from runtime.journal.recorder import InMemoryJournalRecorder
from runtime.journal.models import JournalEventType
from runtime.discharge.cc_d18_journal import record_d18_cc_tick
from tests.test_d18_discharge_offline import program

FIXTURE = Path(__file__).parent / "fixtures" / "bw600_fx_native_off_frames.json"


def sample_attempt():
    return DischargeAttempt("native-cc-existing-attempt", program(), 0.)


def replay_rows():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def managed_bridge():
    epoch = replay_rows()[0]["raw"].split(":", 1)[0]
    return BW600NativeCCBridge(
        device_reference="captured:fx",
        attempt=sample_attempt(),
        ownership=LoadOwnership.managed(ManagedLoadBinding(
            "native-cc-existing-attempt", "captured:fx", "port:synthetic",
            "accepted-start:synthetic", epoch,
        )),
    )


def test_default_passive_does_not_interfere_with_manual_panel():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
    )
    pairs = []
    for row in replay_rows():
        result = bridge.step(
            entity=row["entity"], value=row["raw"],
            received_s=row["received_s"],
        )
        if result.native_pair_received:
            pairs.append(result)
    assert pairs
    assert all(not x.request_off for x in pairs)
    assert not bridge.attempt.stopped
    assert bridge.attempt.observed_ah == 0
    assert not bridge.expire_unobserved().request_off
    assert not bridge.step(
        entity="MCU Live Frame", value="bad", received_s=1000.,
        cancel=True,
    ).request_off


def test_managed_replay_without_independent_witness_latches_stop():
    bridge = managed_bridge()
    for row in replay_rows():
        result = bridge.step(
            entity=row["entity"], value=row["raw"],
            received_s=row["received_s"],
        )
        if result.native_pair_received:
            break
    assert result.request_off
    assert result.tick.decision.reason is Reason.DATA
    assert bridge.attempt.observed_ah == 0
    assert bridge.attempt.observed_wh == 0
    assert bridge.expire_unobserved().request_off


def test_managed_deadline_latches_stop_but_requires_original_owner_acceptance():
    bridge = managed_bridge()
    port = object()
    owner = SimpleNamespace(
        port=port, stop=AsyncMock(return_value=None),
        execution_port_reference="port:synthetic",
        physical_acceptance_proven=False,
    )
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
    owner.stop.assert_not_awaited()
    owner.physical_acceptance_proven = True
    assert asyncio.run(
        bridge.request_original_stop(owner=owner, port=port)
    ) is False  # no independent physical OFF evidence
    owner.stop.assert_awaited_once()


def test_managed_malformed_frame_requests_d18_stop():
    bridge = managed_bridge()
    result = bridge.step(
        entity="MCU Live Frame", value="bad-payload", received_s=10.,
    )
    assert result.request_off
    assert result.tick.decision.reason is Reason.DATA


def test_original_D18_tick_flows_into_existing_journal():
    bridge = managed_bridge()
    tick = bridge.expire_unobserved().tick
    journal = InMemoryJournalRecorder()
    entry = record_d18_cc_tick(journal, tick, timestamp_s=1730000000.)
    assert entry.event_type is JournalEventType.EVIDENCE
    assert entry.details["physical_off_proven"] is False
    assert entry.details["stop_requested"] is True
    assert journal.tail(1) == (entry,)


def test_native_bridge_rejects_bad_receipt_time_without_advancing_attempt():
    bridge = managed_bridge()
    row = replay_rows()[0]
    with pytest.raises(ValueError):
        bridge.step(entity=row["entity"], value=row["raw"],
                    received_s=float("nan"))
    assert bridge.attempt.stopped is False


def test_managed_cancel_before_second_native_frame_requests_stop_immediately():
    bridge = managed_bridge()
    row = replay_rows()[0]
    result = bridge.step(
        entity=row["entity"], value=row["raw"],
        received_s=row["received_s"], cancel=True,
    )
    assert result.request_off is True
    assert bridge.attempt.stopped is True


def test_manual_unknown_never_dispatches_stop():
    bridge = BW600NativeCCBridge(
        device_reference="captured:fx", attempt=sample_attempt(),
        ownership=LoadOwnership.manual(),
    )
    result = bridge.expire_unobserved()
    assert result.authority is LoadAuthority.MANUAL
    assert not result.request_off
    owner = SimpleNamespace(port=object(), stop=AsyncMock())
    assert asyncio.run(bridge.request_original_stop(
        owner=owner, port=owner.port,
    )) is False
    owner.stop.assert_not_awaited()


def test_managed_binding_must_match_attempt():
    with pytest.raises(ValueError):
        BW600NativeCCBridge(
            device_reference="captured:fx", attempt=sample_attempt(),
            ownership=LoadOwnership.managed(ManagedLoadBinding(
                "other", "captured:fx", "port", "start", "epoch",
            )),
        )
