"""BW600 CC writes to the existing journal interface, never a new store."""
import pytest

from runtime.discharge.cc_journal_adapter import append_cc_observation
from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, Scope, resolve_cc,
)
from runtime.discharge.cc_measurements import CCSample
from runtime.discharge.cc_session import CCSession
from runtime.discharge.stop_policy import Limits, Reason
from runtime.journal.recorder import InMemoryJournalRecorder
from runtime.journal.models import JournalEventType


def test_cc_telemetry_and_stop_use_existing_journal_recorder():
    profile = resolve_cc(
        BatteryCCSource("leoch72", 72, 6, 12, "model-C20"),
        CCSelection(Scope.PACK, ProfileKind.STANDARD),
    )
    session = CCSession(profile, Limits(200, 200, 1, 15, 5, 80, 1))
    journal = InMemoryJournalRecorder()
    session.observe(CCSample(0, 12.5, 3.6), wall_s=0, max_gap_s=2)
    item = append_cc_observation(journal, session, timestamp_s=123)
    assert item.event_type == JournalEventType.TELEMETRY
    assert item.details["battery_id"] == "leoch72"
    decision = session.observe(CCSample(1, 10.5, 3.6), wall_s=1, max_gap_s=2)
    assert decision.reason is Reason.ENDPOINT
    terminal = append_cc_observation(
        journal, session, timestamp_s=124, terminal=True,
    )
    assert terminal.event_type == JournalEventType.EVIDENCE
    assert terminal.details["physical_off_proven"] is False
    assert terminal.details["normative_result_proven"] is False
    assert len(journal.tail()) == 2


def test_missing_source_time_rejected():
    profile = resolve_cc(
        BatteryCCSource("leoch72", 72, 6, 12, "model-C20"),
        CCSelection(Scope.CELL, ProfileKind.STANDARD),
    )
    session = CCSession(profile, Limits(200, 200, 1, 15, 5, 80, 1))
    with pytest.raises(ValueError):
        append_cc_observation(InMemoryJournalRecorder(), session,
                              timestamp_s=float("nan"))
