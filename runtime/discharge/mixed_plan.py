"""D29 disposable-snapshot plan/receipt extension of existing D08.
No physical proof producer, no new database or execution owner.
"""
from dataclasses import dataclass,replace
import json
from math import isfinite
from runtime.discharge.mixed_budget import DirectionLimits,phases,reserve_mixed
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.strategy.recovery_budget_ledger import settle_exposure

@dataclass(frozen=True)
class MixedPlan:
    recipe_json:str
    limits:DirectionLimits
    charge_ceiling_v:float
    charge_ceiling_a:float
    def __post_init__(self):
        if not isinstance(self.limits,DirectionLimits):raise ValueError("direction limits")
        if not isinstance(self.recipe_json,str):raise ValueError("recipe document")
        self.recipe()
    def recipe(self):
        d=json.loads(self.recipe_json)
        if set(d)!={"id","version","steps"}:raise ValueError("recipe document")
        return parse_recipe(d,max_voltage_v=self.charge_ceiling_v,
                max_current_a=self.charge_ceiling_a,allow_load_draft=True)

def decode_mixed(data):
    if data is None:return None
    if set(data)!={"recipe_json","limits","charge_ceiling_v","charge_ceiling_a"}:
        raise ValueError("invalid mixed plan document")
    return MixedPlan(data["recipe_json"],DirectionLimits(**data["limits"]),
                     data["charge_ceiling_v"],data["charge_ceiling_a"])

def check_plan(ledger):
    m=ledger.plan.mixed
    if not isinstance(m,MixedPlan):raise ValueError("mixed plan missing")
    r=m.recipe()
    phases(ledger,r)
    if ledger.plan.identity.recipe_scope!=f"step:{r.recipe_id}:{r.version}":
        raise ValueError("mixed recipe scope mismatch")
    return r

@dataclass(frozen=True)
class DualOff:
    operation_id:str
    rd_reference:str
    bw_reference:str
    path_reference:str
    process_epoch:str
    request_started_s:float
    observed_upper_s:float

def dual_matches(ledger,s):
    x=s.dual
    if not isinstance(x,DualOff) or s.at is None:return False
    refs=(x.rd_reference,x.bw_reference,x.path_reference)
    if not all(isinstance(v,str) and v.strip() for v in refs) or len(set(refs))!=3:return False
    if not all(type(v) in (float,int) and isfinite(v) and v>=0 for v in
               (x.request_started_s,x.observed_upper_s)):return False
    if (x.operation_id!=s.operation_id or x.process_epoch!=s.at.process_epoch
            or x.request_started_s!=s.request_started_elapsed_s
            or x.request_started_s<ledger.pending.at.upper_s
            or not x.request_started_s<=x.observed_upper_s<=s.at.upper_s):return False
    for e in ledger.entries[:-1]:
        if e.settlement is not None and e.settlement.dual is not None:
            prior=e.settlement.dual
            if set(refs)&{prior.rd_reference,prior.bw_reference,prior.path_reference}:return False
    return True

def reserve_persisted(ledger,proposal):
    from runtime.charge.strategy.recovery_budget_ledger import reserve_exposure
    if ledger.plan.mixed is None:return reserve_exposure(ledger,proposal)
    return reserve_mixed(ledger,check_plan(ledger),proposal,ledger.plan.mixed.limits)

def settle_persisted(ledger,s):
    if ledger.plan.mixed is None:
        if s.dual is not None:raise ValueError("unexpected mixed evidence")
        return settle_exposure(ledger,s)
    check_plan(ledger)
    if ledger.pending is None:raise ValueError("no pending exposure")
    # Independent evidence references here are synthetic stand-ins. A valid
    # structured record does not establish actual physical OFF.
    return settle_exposure(ledger,replace(s,verified_off=s.verified_off and dual_matches(ledger,s)))
