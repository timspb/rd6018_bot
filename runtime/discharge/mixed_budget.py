"""D28 pure candidate extension of existing D08 ledger, not a new journal.
No hardware/clock producer. Direction comes from the immutable recipe step,
never from measured sign or caller classification. All reservations use the
existing conservative program U/I ceilings, including through-OFF exposure.
"""
from dataclasses import dataclass
from math import isfinite,nextafter,inf
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetLedger,ExposureReservation,OffSettlement,reserve_exposure,settle_exposure)
from runtime.charge.programs.recipe_schema import Recipe,recipe_content_digest
from runtime.charge.programs.recipe_dispatch import propose_action
from runtime.charge.programs.recipe_engine import StepDecision,StepState
from runtime.discharge.recipe_draft import LOAD_ACTIONS,inspect_mixed_steps

@dataclass(frozen=True)
class DirectionLimits:
    charge_ah:float
    charge_wh:float
    discharge_ah:float
    discharge_wh:float
    def __post_init__(self):
        if not all(type(x) in (int,float) and isfinite(x) and x>0 for x in
                   (self.charge_ah,self.charge_wh,self.discharge_ah,self.discharge_wh)):
            raise ValueError("explicit positive direction limits")

@dataclass(frozen=True)
class Dose:
    active_s:float
    ah:float
    wh:float

def upper(x):
    y=nextafter(x,inf)
    if not isfinite(y): raise ValueError("nonfinite upper bound")
    return y

def phases(ledger,recipe):
    if not isinstance(recipe,Recipe) or recipe.digest!=ledger.plan.identity.recipe_digest or (
        recipe_content_digest(recipe.recipe_id,recipe.version,recipe.steps)!=recipe.digest):
        raise ValueError("mixed recipe identity mismatch")
    if not any(s["action"] in LOAD_ACTIONS for s in recipe.steps) or inspect_mixed_steps(recipe.steps):
        raise ValueError("invalid mixed phase sequence")
    active=[(f"step:{n}",n,s) for n,s in enumerate(recipe.steps)
            if s["action"]=="set" or s["action"] in LOAD_ACTIONS]
    if {p.phase_id for p in ledger.plan.phases}!={p[0] for p in active}:
        raise ValueError("mixed phase coverage mismatch")
    return active

def project(ledger,recipe):
    """Booked upper bounds, NOT measured Qin/Qout and NOT signed/net energy.
    Unknown settlement makes aggregate unknown, not zero or a refund.
    Pending reservations are booked but not actual observed consumption.
    """
    active=phases(ledger,recipe)
    if ledger.invalid_reason is not None:return None
    totals={"charge":0.,"discharge":0.}
    for k,e in enumerate(ledger.entries):
        if k>=len(active) or e.reservation.phase_id!=active[k][0]:
            raise ValueError("mixed ledger sequence mismatch")
        direction="charge" if active[k][2]["action"]=="set" else "discharge"
        totals[direction]=upper(totals[direction]+e.reservation.through_off_upper_s)
    d=ledger.plan.program.domain
    def dose(s):
        if s==0:return Dose(0.,0.,0.)
        return Dose(s,upper(upper(s*d.max_current_a)/3600),
                    upper(upper(upper(s*d.max_current_a)*d.max_voltage_v)/3600))
    return {k:dose(v) for k,v in totals.items()}

def reserve_mixed(ledger,recipe,proposal,limits):
    """Candidate pre-reservation validator; must eventually run inside existing
    reviewed transaction with direction limits stored in its immutable plan.
    Here limits injected for fake tests only, never a production authorization.
    """
    if not isinstance(limits,DirectionLimits):raise ValueError("direction limits required")
    active=phases(ledger,recipe)
    k=len(ledger.entries)
    if k>=len(active) or proposal.phase_id!=active[k][0]:
        raise ValueError("mixed step sequence mismatch")
    _,n,s=active[k]
    expected=propose_action(recipe,StepDecision(StepState(recipe.digest,n,0.),False,False,
                                             s["action"],dict(s["params"])))
    if proposal.operation_id!=expected.action_id:raise ValueError("mixed action identity mismatch")
    params=s["params"]
    if s["action"]=="set": u,i=params["voltage_v"],params["current_a"]
    else:
        # Reserve at least the complete reviewed load envelope. The lower
        # working target is not proof of a physical maximum.
        u,i=params["upper_v"],params["current_upper_a"]
    if proposal.enforced_voltage_upper_v<u or proposal.enforced_current_upper_a<i:
        raise ValueError("bound below reviewed envelope")
    duration=s["until"].get("after_seconds",s.get("timeout_seconds"))
    if duration is None or proposal.through_off_upper_s<=duration:
        raise ValueError("missing through-OFF reserve")
    # The original ledger still owns all total, phase, wall, attempt,
    # pending, identity and clock rules. No new reservation mechanism.
    updated=reserve_exposure(ledger,proposal)
    amounts=project(updated,recipe)
    if amounts is None:raise ValueError("unknown exposure")
    for direction,d in amounts.items():
        if d.ah>=getattr(limits,direction+"_ah") or d.wh>=getattr(limits,direction+"_wh"):
            raise ValueError("direction budget exhausted")
    return updated

def settle_mixed(ledger,settlement,*,rd_off,bw_off,path_nonconducting):
    """Fixture contract only. Existing settlement owner must supply actual
    correlated post-request proof for both outputs and the charge path.
    Missing proof invalidates exposure, even when RD receipt alone is valid.
    """
    from dataclasses import replace
    verified=settlement.verified_off and all(x is True for x in
                         (rd_off,bw_off,path_nonconducting))
    return settle_exposure(ledger,replace(settlement,verified_off=verified))
