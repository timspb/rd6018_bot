"""BW600 CC evidence projection into the existing RD journal recorder.

This adapter owns no persistence, clock, session lifetime or actuator. Callers
pass the existing JournalRecorder instance and independently sourced timestamps.
"""
from __future__ import annotations

from math import isfinite

from runtime.discharge.cc_session import CCSession
from runtime.journal.models import (
    ChargeJournalEntry, JournalEventType, JournalSeverity,
)
from runtime.journal.recorder import JournalRecorder


def append_cc_observation(
    recorder: JournalRecorder,
    session: CCSession,
    *,
    timestamp_s: float,
    terminal: bool = False,
) -> ChargeJournalEntry:
    if not isinstance(recorder, JournalRecorder) or not isinstance(session, CCSession):
        raise TypeError("existing_journal_and_CC_session_required")
    if type(timestamp_s) not in (int, float) or not isfinite(timestamp_s) or timestamp_s <= 0:
        raise ValueError("valid_source_timestamp_required")
    report = session.report()
    event_type = (JournalEventType.EVIDENCE if terminal
                  else JournalEventType.TELEMETRY)
    reason = report["stop_reason"]
    entry = ChargeJournalEntry(
        timestamp=float(timestamp_s),
        event_type=event_type,
        stage="BW600_CC",
        short_message=(
            "BW600 CC STOP requested; physical OFF unverified"
            if terminal else
            "BW600 CC sampled observation (offline evidence)"
        ),
        severity=(
            JournalSeverity.WARNING if terminal and reason
            else JournalSeverity.INFO
        ),
        details={
            "battery_id": report["battery_id"],
            "scope": report["scope"],
            "kind": report["kind"],
            "target_a": report["current_target_a"],
            "cutoff_v": report["cutoff_v"],
            "observed_ah": report["ah"],
            "observed_wh": report["wh"],
            "sample_count": report["samples"],
            "telemetry_gaps": report["gaps"],
            "stop_reason": reason,
            # No software state can claim physical OFF or C20 conformance.
            "physical_off_proven": False,
            "normative_result_proven": False,
        },
    )
    recorder.append(entry)
    return entry
