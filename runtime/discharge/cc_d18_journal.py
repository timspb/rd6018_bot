"""Project authoritative D18 load ticks into the pre-existing RD journal.

Only the original D18 attempt owns active execution; the earlier CCSession
is an offline math/test helper, not a second production engine or session.
No duplicated persistence or scheduler.
"""
from __future__ import annotations

from math import isfinite

from runtime.discharge.offline_monitor import DischargeTick
from runtime.journal.models import ChargeJournalEntry, JournalEventType, JournalSeverity
from runtime.journal.recorder import JournalRecorder


def record_d18_cc_tick(
    journal: JournalRecorder, tick: DischargeTick, *,
    timestamp_s: float,
) -> ChargeJournalEntry:
    if not isinstance(journal, JournalRecorder) or not isinstance(tick, DischargeTick):
        raise TypeError("existing_journal_and_D18_tick_required")
    if type(timestamp_s) not in (float, int) or not isfinite(timestamp_s) or timestamp_s <= 0:
        raise ValueError("valid_source_timestamp_required")
    attempt = tick.attempt
    data = tick.metadata()
    entry = ChargeJournalEntry(
        timestamp=float(timestamp_s),
        event_type=(JournalEventType.EVIDENCE
                    if tick.decision.request_off else JournalEventType.TELEMETRY),
        stage="BW600_D18_CC",
        short_message=(
            "D18 discharge OFF requested; independent physical OFF pending"
            if tick.decision.request_off else "D18 qualified discharge observation"
        ),
        severity=(JournalSeverity.WARNING if tick.decision.request_off
                  else JournalSeverity.INFO),
        details={
            "session_id": attempt.session_id,
            "battery_id": attempt.program.battery_id,
            "stop_reason": data["reason"],
            "result": data["result"],
            "stop_requested": data["request_off"],
            "observed_ah": data["observed_ah"],
            "observed_wh": data["observed_wh"],
            "possibly_on_s": data["possibly_on_s"],
            "qualified_coverage": data["qualified_coverage"],
            "physical_off_proven": False,
            "start_authorized": False,
        },
    )
    journal.append(entry)
    return entry
