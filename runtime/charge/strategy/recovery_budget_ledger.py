"""Immutable conservative recovery reservation state; no actuator authority.

All time bounds are supplied by the existing execution/clock owner. The
ledger never treats a sampled Ah/Wh total, wall-clock subtraction, command
ACK, or nominal lease setting as proof of bounded physical exposure.
"""
from __future__ import annotations
from dataclasses import dataclass, replace, asdict, is_dataclass
import math

from .recovery_budget import (
    DesulfationResearchDomain, RecoveryScopeBudget, RecoveryBudgetPair,
    ResearchBudgetWindow,
)


def _text(x):
    return isinstance(x,str) and bool(x.strip())


def _number(x, *, positive=False):
    return type(x) in (int,float) and math.isfinite(x) and (x>0 if positive else x>=0)


@dataclass(frozen=True)
class BudgetIdentity:
    session_id: str
    battery_id: str
    review_id: int
    recipe_scope: str
    recipe_digest: str

    def __post_init__(self):
        if (not all(_text(x) for x in (self.session_id,self.battery_id,self.recipe_scope,self.recipe_digest))
                or type(self.review_id) is not int or self.review_id<=0):
            raise ValueError("budget identity incomplete")


@dataclass(frozen=True)
class ScopeLimits:
    domain: DesulfationResearchDomain
    max_wall_s: float
    max_attempts: int

    def __post_init__(self):
        if (not isinstance(self.domain,DesulfationResearchDomain)
                or not _number(self.max_wall_s,positive=True)
                or type(self.max_attempts) is not int or self.max_attempts<=0):
            raise ValueError("invalid scope limits")


@dataclass(frozen=True)
class PhaseLimits:
    phase_id: str
    limits: ScopeLimits

    def __post_init__(self):
        if not _text(self.phase_id) or not isinstance(self.limits,ScopeLimits):
            raise ValueError("invalid phase identity")


def validate_plan_limits(program: ScopeLimits, phases: tuple[PhaseLimits,...]):
    if (not isinstance(program,ScopeLimits) or type(phases) is not tuple or not phases
            or any(not isinstance(p,PhaseLimits) for p in phases)
            or len({p.phase_id for p in phases})!=len(phases)):
        raise ValueError("invalid immutable program plan")
    for p in phases:
        if (p.limits.domain.max_voltage_v>program.domain.max_voltage_v
                or p.limits.domain.max_current_a>program.domain.max_current_a):
            raise ValueError("phase outside program electrical domain")


@dataclass(frozen=True)
class BudgetPlan:
    identity: BudgetIdentity
    program: ScopeLimits
    phases: tuple[PhaseLimits,...]
    # Draft-only D28/D29 mixed preview. Real reviewed D08 owner remains
    # charge-only until BW600-FX A1-A7 and dual physical OFF acceptance.
    mixed: object | None = None

    def __post_init__(self):
        if not isinstance(self.identity,BudgetIdentity):
            raise ValueError("invalid budget identity")
        validate_plan_limits(self.program,self.phases)
        if self.mixed is not None:
            from runtime.discharge.mixed_plan import MixedPlan,decode_mixed
            if not isinstance(self.mixed,MixedPlan):
                # D29 research fixtures are a separate frozen dataclass.
                # Decode their exact documented shape into our single
                # canonical type; arbitrary dicts/unknown fields are denied.
                if not is_dataclass(self.mixed) or isinstance(self.mixed,type):
                    raise ValueError("mixed preview needs typed immutable plan")
                try:
                    canonical=decode_mixed(asdict(self.mixed))
                except (TypeError,KeyError,ValueError,AttributeError) as exc:
                    raise ValueError("mixed preview plan cannot be normalized") from exc
                object.__setattr__(self,"mixed",canonical)


@dataclass(frozen=True)
class ElapsedBounds:
    """Elapsed since pre-exposure program origin, with independent provenance.

    A new process cannot reconstruct these bounds from its monotonic clock
    alone. The first implementation disallows further reservation across
    process epochs rather than silently resetting the clock.
    """
    process_epoch: str
    lower_s: float
    upper_s: float
    reference: str

    def __post_init__(self):
        if (not _text(self.process_epoch) or not _text(self.reference)
                or not _number(self.lower_s) or not _number(self.upper_s)
                or self.lower_s>self.upper_s):
            raise ValueError("elapsed bounds unavailable")


@dataclass(frozen=True)
class ExposureReservation:
    operation_id: str
    phase_id: str
    at: ElapsedBounds
    through_off_upper_s: float
    enforced_voltage_upper_v: float
    enforced_current_upper_a: float
    bounds_reference: str

    def __post_init__(self):
        if (not all(_text(x) for x in (self.operation_id,self.phase_id,self.bounds_reference))
                or not isinstance(self.at,ElapsedBounds)
                or not all(_number(x,positive=True) for x in (
                    self.through_off_upper_s,self.enforced_voltage_upper_v,self.enforced_current_upper_a))):
            raise ValueError("reservation requires proven finite bounds")


@dataclass(frozen=True)
class OffSettlement:
    """Result from existing OFF proof owner, not a physical proof producer."""
    operation_id: str
    at: ElapsedBounds | None
    verified_off: bool
    evidence_reference: str
    receipt_key: str | None = None
    request_started_elapsed_s: float | None = None
    # Typed, source-only D29 dual OFF receipt. No sensor/driver here.
    dual: object | None = None

    def __post_init__(self):
        if (not _text(self.operation_id) or type(self.verified_off) is not bool
                or not isinstance(self.evidence_reference,str)
                or (self.receipt_key is not None and not _text(self.receipt_key))
                or (self.request_started_elapsed_s is not None and not _number(self.request_started_elapsed_s))
                or (self.at is not None and not isinstance(self.at,ElapsedBounds))):
            raise ValueError("invalid settlement")
        if self.dual is not None:
            from runtime.discharge.mixed_plan import DualOff
            if not isinstance(self.dual,DualOff):
                if not is_dataclass(self.dual) or isinstance(self.dual,type):
                    raise ValueError("invalid dual OFF type")
                try:
                    canonical=DualOff(**asdict(self.dual))
                except (TypeError,ValueError,AttributeError) as exc:
                    raise ValueError("invalid dual OFF document") from exc
                object.__setattr__(self,"dual",canonical)


@dataclass(frozen=True)
class ReservationEntry:
    reservation: ExposureReservation
    settlement: OffSettlement | None = None


@dataclass(frozen=True)
class ProgramRetirement:
    """Explicit terminal retirement; may not make unknown exposure known."""
    reason: str
    verified_off: bool
    evidence_reference: str

    def __post_init__(self):
        if not _text(self.reason) or self.verified_off is not True or not _text(self.evidence_reference):
            raise ValueError("terminal retirement requires independent OFF proof")


@dataclass(frozen=True)
class BudgetHalt:
    reason: str

    def __post_init__(self):
        if not _text(self.reason):
            raise ValueError("halt reason required")


@dataclass(frozen=True)
class BudgetLedger:
    plan: BudgetPlan
    origin: ElapsedBounds
    initial_off_reference: str
    entries: tuple[ReservationEntry,...] = ()
    invalid_reason: str | None = None
    retirement: ProgramRetirement | None = None
    reviewed: bool = False
    halt: BudgetHalt | None = None

    def __post_init__(self):
        if (not isinstance(self.plan,BudgetPlan) or not isinstance(self.origin,ElapsedBounds)
                or self.origin.lower_s!=0 or self.origin.upper_s!=0
                or not _text(self.initial_off_reference) or type(self.reviewed) is not bool):
            raise ValueError("pre-exposure origin and OFF proof required")
        if self.plan.mixed is not None:
            from runtime.discharge.mixed_plan import check_plan
            check_plan(self)

    @property
    def pending(self):
        return self.entries[-1].reservation if self.entries and self.entries[-1].settlement is None else None

    @property
    def last_clock(self):
        if not self.entries:
            return self.origin
        entry=self.entries[-1]
        return entry.settlement.at if entry.settlement is not None else entry.reservation.at

    @property
    def reserved_program_s(self):
        if self.invalid_reason is not None:
            return None
        return _upper_sum(e.reservation.through_off_upper_s for e in self.entries)


def _upper_sum(values):
    total=0.
    for x in values:
        total=math.nextafter(total+x,math.inf)
    return total


def _same_clock(ledger,at):
    last=ledger.last_clock
    return (isinstance(at,ElapsedBounds) and last is not None
            and at.process_epoch==ledger.origin.process_epoch==last.process_epoch
            and at.lower_s>=last.upper_s and at.upper_s>=last.upper_s)


def _scope(limits,entries,phase_origin_lower_s,proposal):
    d=limits.domain
    charged=_upper_sum(e.reservation.through_off_upper_s for e in entries)
    # A prepaid worst-case reservation can exceed wall time actually elapsed
    # after early OFF. Use a conservative wall upper bound too, never refund.
    wall=max(charged,proposal.at.upper_s-phase_origin_lower_s)
    # Charge immutable domain ceilings, not the new working target: a
    # lower later setpoint can never retroactively reclaim earlier budget.
    return RecoveryScopeBudget(d,limits.max_wall_s,wall,proposal.through_off_upper_s,
        limits.max_attempts,len(entries),1,
        ResearchBudgetWindow(charged,proposal.through_off_upper_s,d.max_voltage_v,d.max_current_a))


def assess_reservation(ledger: BudgetLedger, proposal: ExposureReservation):
    """Both scopes are evaluated against cumulative prior reservations."""
    if ledger.halt is not None or ledger.retirement is not None or ledger.invalid_reason is not None or ledger.pending is not None:
        raise ValueError("unresolved exposure; containment/review required")
    if not _same_clock(ledger,proposal.at):
        raise ValueError("elapsed bounds discontinuous; no restart authorization")
    if any(e.reservation.operation_id==proposal.operation_id for e in ledger.entries):
        raise ValueError("operation identity already reserved")
    phase=next((p for p in ledger.plan.phases if p.phase_id==proposal.phase_id),None)
    if phase is None:
        raise ValueError("phase not in immutable plan")
    if any(proposal.enforced_voltage_upper_v>d.max_voltage_v
           or proposal.enforced_current_upper_a>d.max_current_a
           for d in (phase.limits.domain,ledger.plan.program.domain)):
        raise ValueError("enforced bounds outside reviewed domain")
    phase_entries=tuple(e for e in ledger.entries if e.reservation.phase_id==phase.phase_id)
    phase_origin=(phase_entries[0].reservation.at.lower_s if phase_entries else proposal.at.lower_s)
    pair=RecoveryBudgetPair(_scope(phase.limits,phase_entries,phase_origin,proposal),
                            _scope(ledger.plan.program,ledger.entries,0.,proposal))
    return pair


def reserve_exposure(ledger: BudgetLedger, proposal: ExposureReservation) -> BudgetLedger:
    pair=assess_reservation(ledger,proposal)
    if not all(a.can_continue for a in pair.assess()):
        raise ValueError("phase/program budget cannot reserve exposure")
    return replace(ledger,entries=ledger.entries+(ReservationEntry(proposal),))


def settle_exposure(ledger: BudgetLedger, settlement: OffSettlement) -> BudgetLedger:
    """Full charge remains spent even if command never executed or OFF early."""
    pending=ledger.pending
    if pending is None or settlement.operation_id!=pending.operation_id:
        raise ValueError("settlement does not match pending reservation")
    if ledger.invalid_reason is not None or ledger.retirement is not None:
        raise ValueError("ledger already invalidated or retired")
    reason=None
    if (not settlement.verified_off or not _text(settlement.evidence_reference)
            or not _same_clock(ledger,settlement.at)):
        reason="unknown_exposure_or_off"
    elif any(e.settlement is not None and e.settlement.verified_off
             and (e.settlement.evidence_reference==settlement.evidence_reference
                  or (settlement.receipt_key is not None
                      and e.settlement.receipt_key==settlement.receipt_key))
             for e in ledger.entries[:-1]):
        reason="off_evidence_replayed"
    elif ledger.reviewed and (settlement.receipt_key is None
                             or settlement.request_started_elapsed_s is None):
        reason="typed_off_evidence_missing"
    elif (settlement.request_started_elapsed_s is not None
          and settlement.request_started_elapsed_s<pending.at.upper_s):
        reason="off_request_predates_reservation"
    elif settlement.at.upper_s-pending.at.lower_s>pending.through_off_upper_s:
        reason="reservation_exposure_overrun"
    return replace(ledger,entries=ledger.entries[:-1]+(ReservationEntry(pending,settlement),),
                   invalid_reason=reason)


def retire_program(ledger: BudgetLedger, retirement: ProgramRetirement) -> BudgetLedger:
    """Retire, never resume or reconcile elapsed by assertion.

    If a reservation was unresolved, physical OFF now does not prove
    when OFF occurred. Keep its exposure unknown permanently.
    """
    # A draft mixed journal is not a substitute for accepted independent
    # physical BW/RD/XH OFF. Never retire it on a charge-only receipt.
    if ledger.plan.mixed is not None:
        raise ValueError("mixed retirement needs accepted dual physical OFF owner")
    if not isinstance(retirement,ProgramRetirement) or ledger.retirement is not None:
        raise ValueError("invalid terminal retirement")
    reason=ledger.invalid_reason
    if ledger.pending is not None:
        reason=reason or "unknown_exposure_at_retirement"
    return replace(ledger,retirement=retirement,invalid_reason=reason)

def halt_program(ledger: BudgetLedger, halt: BudgetHalt) -> BudgetLedger:
    """Stop new exposure, but preserve pending reservation for OFF settlement."""
    if not isinstance(halt,BudgetHalt) or ledger.halt is not None or ledger.retirement is not None:
        raise ValueError("invalid program halt")
    return replace(ledger,halt=halt)
