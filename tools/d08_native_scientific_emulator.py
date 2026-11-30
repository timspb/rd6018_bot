"""Synthetic-only Native phase/ledger model, NOT a runtime executor.

This explicit scientific dry-run exercises the SAME budget state machine and
journal event encoding as the existing production recovery_budget_store,
including re-entry, replay and restart. Hardware is a local deterministic
fake with an independently modeled OFF; no Modbus, ESP, GPIO, HA or START.
Its times and electrical bounds are test fiction and MUST NEVER be used for
production physical claims or default recipes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,BudgetLedger,BudgetPlan,ScopeLimits,PhaseLimits,
    ElapsedBounds,ExposureReservation,OffSettlement,ProgramRetirement,
    reserve_exposure,settle_exposure,retire_program,
)
from runtime.charge.strategy.native_budget_coverage import ALL_PHASES
from application.recovery_budget_store import _initial,_encode,_reservation,_settlement


# Scripted transitions are synthetic test stimuli, not a second production
# control engine or a recipe for a physical battery.
SYNTHETIC_STAGES=(
    "native:PREP","native:MAIN","native:DESULFATION",
    "native:SAFE_WAIT","native:MAIN","native:DESULFATION",
    "native:SAFE_WAIT","native:MAIN","native:MIX",
    "native:COOLING","native:STORAGE",
)


@dataclass(frozen=True)
class ScientificModelResult:
    phases: tuple[str,...]
    spent_attempts: int
    spent_upper_s: float
    restarts: int
    terminal_output_off: bool
    retired: bool
    invalid_reason: str | None
    events_replayed: int
    adaptive_rules: tuple[str,...]

    def metadata(self) -> dict[str,Any]:
        from dataclasses import asdict
        return {**asdict(self),"synthetic_hardware_only":True,
                "physical_start_authorized":False}


def _synthetic_plan() -> BudgetLedger:
    """All numerical values are invented ONLY for the virtual model."""
    phase_domain=DesulfationResearchDomain(
        "SYNTHETIC_ONLY:phase_model",18.,2.,180.,.15,3.)
    program_domain=DesulfationResearchDomain(
        "SYNTHETIC_ONLY:whole_program",18.,2.,600.,.5,8.)
    phases=tuple(PhaseLimits(name,ScopeLimits(phase_domain,600.,3))
                 for name in ALL_PHASES)
    plan=BudgetPlan(BudgetIdentity("synthetic-native-program","synthetic-battery",
        1,"native:SYNTHETIC_ONLY","synthetic-only-recipe-digest"),
        ScopeLimits(program_domain,1000.,12),phases)
    return BudgetLedger(plan,ElapsedBounds("fake-continuous-clock",0.,0.,
        "SYNTHETIC_ONLY:model origin"),
        "SYNTHETIC_ONLY:independent initial output OFF callback",
        reviewed=True)


def _replay(journal: list[tuple[str,str]]) -> BudgetLedger:
    """Rehydrate exactly with the existing budget journal wire decoders."""
    if not journal or journal[0][0]!="BEGIN":
        raise ValueError("synthetic journal missing begin")
    ledger=_initial(journal[0][1])
    for event,payload in journal[1:]:
        if event=="RESERVE":
            ledger=reserve_exposure(ledger,_reservation(payload))
        elif event=="SETTLE":
            ledger=settle_exposure(ledger,_settlement(payload))
        elif event=="RETIRE":
            from json import loads
            ledger=retire_program(ledger,ProgramRetirement(**loads(payload)))
        else:
            raise ValueError("unknown synthetic budget event")
    return ledger


def run_synthetic_native_model(*, failed_off_at: int | None = None,
                               restart_at: int = 4) -> ScientificModelResult:
    """Virtual pre-ON RESERVE, fake on/off, SETTLE, re-entry and final OFF.

    This is deliberately not callable by charging software: only local
    synthetic ledger inputs are created in this pure research harness.
    Hardware 'proof' is an assertion of the fake's own deterministic state.
    A failed fake OFF leaves an invalid/pending or failed settlement; no new
    exposure may be admitted and no terminal success may be reported.
    """
    ledger=_synthetic_plan()
    journal=[("BEGIN",_encode(ledger))]
    output_on=False
    restarts=0
    adaptive_rules=[]
    for index,phase in enumerate(SYNTHETIC_STAGES):
        if index==restart_at:
            ledger=_replay(journal)
            restarts+=1
            if ledger.pending is not None or output_on:
                raise RuntimeError("synthetic restart cannot assume OFF")
        # The virtual clock is independently maintained by the harness. It
        # does not reset at a simulated process restart.
        start=float(index*30+1)
        at=ElapsedBounds("fake-continuous-clock",start,start,
                         "SYNTHETIC_ONLY:independent elapsed model")
        operation_id=f"operation-{index}-{phase}"
        if phase=="native:DESULFATION":
            operation_id=("synthetic-desulf-lower" if not adaptive_rules
                          else "synthetic-desulf-alternative")
        reservation=ExposureReservation(operation_id,phase,at,
            20.,18.,2.,"SYNTHETIC_ONLY:modeled bounded physical cutoff")
        if phase=="native:DESULFATION":
            # Use canonical P01-P12 policy and same real ledger for the
            # adaptation decision. Prior candidate IDs survive restart.
            from runtime.charge.strategy.adaptive_desulf_sequence import (
                AdaptiveDisposition,choose_adaptive_desulf_operation,
            )
            from runtime.charge.strategy.desulfation import (
                DesulfationExposure,DesulfationTarget,
            )
            from runtime.charge.strategy.recovery_method_policy import (
                ReviewedAlternative,RecoveryMethodContext,
            )
            from runtime.charge.evidence.service_assessment import FunctionalResult
            from runtime.charge.strategy.recovery_budget_ledger import assess_reservation
            alternatives=(
                ReviewedAlternative("synthetic-desulf-lower",
                    DesulfationTarget(17.,.7),"SYNTHETIC review lower-I"),
                ReviewedAlternative("synthetic-desulf-alternative",
                    DesulfationTarget(16.8,.65),"SYNTHETIC reviewed alternative"),
            )
            pair=assess_reservation(ledger,reservation)
            context=RecoveryMethodContext(pair,FunctionalResult(),True,
                False,True,False,not adaptive_rules,
                alternatives=alternatives,
                independent_reason=("SYNTHETIC:independent rest assessment"
                                    if adaptive_rules else ""))
            exposure=DesulfationExposure(0.,0.,0.,17.,.8,
                DesulfationTarget(17.,1.),"CC",True,True)
            candidate=choose_adaptive_desulf_operation(
                ledger.plan.phases[2].limits.domain,exposure,
                context=context,ledger=ledger,
                independent_rest_comparable=bool(adaptive_rules))
            if (candidate.disposition is not AdaptiveDisposition.CANDIDATE
                    or candidate.alternative_id!=operation_id):
                raise RuntimeError(f"synthetic adaptive DESULF not selected: {candidate.metadata()}")
            adaptive_rules.append(candidate.rule)
        # Same immutable budget policy used by real STEP recipes applies
        # before the synthetic model supplies energy.
        ledger=reserve_exposure(ledger,reservation)
        journal.append(("RESERVE",_encode(reservation)))
        assert output_on is False
        output_on=True
        # Fake hardware produces its own OFF state, not an ACK interpreted
        # as real RD6018 evidence.
        if failed_off_at != index:
            output_on=False
        end=start+8.
        settlement=OffSettlement(reservation.operation_id,
            ElapsedBounds("fake-continuous-clock",end,end,
                          "SYNTHETIC_ONLY:fake independent OFF clock"),
            not output_on,
            (f"SYNTHETIC_ONLY:callback-off-{index}" if not output_on else ""),
            receipt_key=(f"fake-r18-{index}" if not output_on else None),
            request_started_elapsed_s=start+1.)
        ledger=settle_exposure(ledger,settlement)
        journal.append(("SETTLE",_encode(settlement)))
        if ledger.invalid_reason is not None:
            break
    if ledger.invalid_reason is None and not output_on and ledger.pending is None:
        retirement=ProgramRetirement("SYNTHETIC_ONLY:final_storage_terminal_off",
            True,"SYNTHETIC_ONLY:last_fresh_OFF_state")
        ledger=retire_program(ledger,retirement)
        journal.append(("RETIRE",_encode(retirement)))
    rehydrated=_replay(journal)
    if rehydrated!=ledger:
        raise RuntimeError("synthetic restart replay diverged from canonical ledger")
    return ScientificModelResult(
        tuple(entry.reservation.phase_id for entry in ledger.entries),
        len(ledger.entries),ledger.reserved_program_s or 0.,restarts,
        not output_on,ledger.retirement is not None,
        ledger.invalid_reason,len(journal),tuple(adaptive_rules))


if __name__=="__main__":
    import json
    print(json.dumps(run_synthetic_native_model().metadata(),indent=2))
