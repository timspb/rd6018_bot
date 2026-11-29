"""Pure in-flight budget deadline check; not a timer or physical bound producer."""
from __future__ import annotations
import math
from .recovery_budget_ledger import BudgetLedger, ElapsedBounds


def check_inflight_budget(ledger: BudgetLedger, *, phase_id: str | None,
                          elapsed: ElapsedBounds, off_upper_s: float) -> None:
    """Reserve enough remaining time to achieve OFF, without refunding exposure.

    The caller must provide an independently established upper bound including
    scheduling/containment latency. Do not infer that bound from the lease.
    During an OFF phase only the program wall clock is relevant.
    """
    if not ledger.reviewed or ledger.halt is not None or ledger.invalid_reason is not None or ledger.retirement is not None:
        raise ValueError("budget_not_available")
    last=ledger.last_clock
    if (not isinstance(elapsed,ElapsedBounds) or last is None
            or elapsed.process_epoch!=ledger.origin.process_epoch
            or elapsed.lower_s<last.upper_s):
        raise ValueError("budget_elapsed_unestablished")
    if type(off_upper_s) not in (float,int) or not math.isfinite(off_upper_s) or off_upper_s<=0:
        raise ValueError("budget_off_bound_unestablished")
    pending=ledger.pending
    if phase_id is None:
        if pending is not None:
            raise ValueError("budget_unsettled_outside_set")
        if elapsed.upper_s>=ledger.plan.program.max_wall_s:
            raise ValueError("budget_program_wall_exhausted")
        return
    if pending is None or pending.phase_id!=phase_id:
        raise ValueError("budget_active_phase_unreserved")
    phase=next(p for p in ledger.plan.phases if p.phase_id==phase_id)
    first=next(e.reservation.at.lower_s for e in ledger.entries if e.reservation.phase_id==phase_id)
    through_off=math.nextafter(elapsed.upper_s+off_upper_s,math.inf)
    if (math.nextafter(through_off-pending.at.lower_s,math.inf)>=pending.through_off_upper_s
            or through_off>=ledger.plan.program.max_wall_s
            or math.nextafter(through_off-first,math.inf)>=phase.limits.max_wall_s):
        raise ValueError("budget_containment_deadline")
