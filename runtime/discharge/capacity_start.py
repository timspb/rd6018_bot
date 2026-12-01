"""Pre-LOAD capacity preparation check against the existing D18 sequence.

Invoke before the sole BW600 owner is asked for Output ON. The caller supplies
timestamps from the existing event/session journal; this module does not poll,
persist, schedule, switch or claim that a journal snapshot is comprehensive.
"""
from __future__ import annotations

from dataclasses import replace
from math import isfinite

from runtime.discharge.offline_monitor import DischargeAttempt
from runtime.discharge.program import DischargeProgram
from runtime.discharge.sequence import SequenceCursor, SequenceStepKind


def bind_prepared_capacity_start(
    cursor: SequenceCursor, attempt: DischargeAttempt, *,
    started_at_s: float, last_state_change_at_s: float,
) -> DischargeAttempt:
    """Bind the exact reviewed charge+REST to a new discharge before ON."""
    if (not isinstance(cursor, SequenceCursor) or cursor.halted
            or cursor.position >= len(cursor.plan.steps)
            or cursor.plan.steps[cursor.position].kind is not SequenceStepKind.DISCHARGE
            or not isinstance(attempt, DischargeAttempt)
            or attempt.last_sample is not None or attempt.sample_count != 0
            or attempt.stop is not None
            or attempt.program != cursor.plan.steps[cursor.position].program
            or attempt.program.mode is not DischargeProgram.CAPACITY
            or attempt.prepared_start_at_s is not None):
        raise ValueError("capacity_start_requires_untouched_reviewed_load_attempt")
    charge=cursor.pending_capacity_charge
    rest=cursor.pending_capacity_rest
    if (charge is None or rest is None
            or not charge.valid_for(attempt.program.battery_id)
            or not rest.valid_for(charge)):
        raise ValueError("capacity_start_missing_matched_charge_and_rest")
    if (type(started_at_s) not in (int,float)
            or type(last_state_change_at_s) not in (int,float)
            or not isfinite(started_at_s) or not isfinite(last_state_change_at_s)
            or not rest.completed_at_s < started_at_s
            or not 0 < last_state_change_at_s <= rest.started_at_s):
        raise ValueError("capacity_start_intervening_event_or_chronology_invalid")
    # The reviewed method (not a project-wide constant) owns freshness.
    limit=attempt.program.max_preparation_age_s
    if limit is None or started_at_s-rest.completed_at_s > limit:
        raise ValueError("capacity_start_preparation_stale_or_age_unreviewed")
    return replace(
        attempt,prepared_start_at_s=started_at_s,
        preparation_charge_session_reference=charge.charge_session_reference,
        preparation_rest_observation_reference=rest.rest_observation_reference,
    )


__all__=["bind_prepared_capacity_start"]
