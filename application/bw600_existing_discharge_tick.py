"""One BW600 wire observation through the accepted D18 discharge reducer.

This is an adapter inside the existing discharge operation, not a BW600
transport process, another hardware executor, or a method-admission service.
The caller already owns actual FX communication and independent A1-A7
physical/electrical metrology. Any missing, invalid or replayed evidence
feeds the same canonical DATA_INVALID -> physical OFF *request* path.
"""
from __future__ import annotations

from collections.abc import Mapping

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, ExternalWitness, admit_discharge_sample,
)
from runtime.discharge.offline_monitor import (
    DischargeAttempt, DischargeTick, observe_discharge,
)


def advance_existing_bw600_discharge(
    attempt: DischargeAttempt, *,
    reader: BW600CandidateReader,
    wire_live: bytes | Mapping,
    wire_settings: bytes | Mapping | None,
    physical: ExternalWitness | None,
    previous_physical: ExternalWitness | None,
    cancel: bool = False,
) -> DischargeTick:
    """Observe exactly one original D18 attempt, never energize the load.

    When an attempt has latched a STOP, not even a new physical wire event
    can resurrect an ON command or add extra Qout/Wout to its terminal value.
    A stale device RUN flag is *never* treated as an OFF confirmation.
    """
    if not isinstance(attempt, DischargeAttempt):
        raise ValueError("existing_typed_discharge_attempt_required")
    if not isinstance(reader, BW600CandidateReader):
        raise ValueError("existing_bw600_candidate_reader_required")
    if type(cancel) is not bool:
        raise ValueError("explicit_boolean_cancel_required")

    # The canonical reducer itself returns the immutable latched STOP.
    if attempt.stopped:
        return observe_discharge(attempt, None)
    try:
        candidate=reader.parse(wire_live,wire_settings)
        qualified=admit_discharge_sample(
            candidate,physical,attempt.program,
            previous_witness=previous_physical,
        )
    except (ValueError,TypeError,KeyError,OverflowError):
        qualified=None
    return observe_discharge(attempt,qualified,cancel=cancel)


__all__=["advance_existing_bw600_discharge"]
