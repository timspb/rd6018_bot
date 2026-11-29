"""Synthetic mixed budget tests against actual canonical D08 ledger and store."""
from dataclasses import replace
import asyncio
import pytest
import database
from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,ScopeLimits,PhaseLimits,BudgetPlan,ElapsedBounds,
    ExposureReservation,OffSettlement,BudgetLedger,BudgetHalt,halt_program)
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_dispatch import propose_action
from runtime.charge.programs.recipe_engine import StepDecision,StepState
from application.recovery_budget_store import create_budget,reserve_budget,settle_budget,read_budget
from d27_load_recipe_test import off,load,LIMITS
from d28_mixed_budget import DirectionLimits,project,reserve_mixed,settle_mixed

def clock(t,epoch="fixture"):
    return ElapsedBounds(epoch,t,t,"synthetic")

def fixture():
    charge={"action":"set","params":{"voltage_v":14.4,"current_a":2},"until":{"after_seconds":60}}
    discharge=load()
    discharge["until"]={"after_seconds":60}
    del discharge["timeout_seconds"]
    r=parse_recipe({"id":"mixed","version":1,"steps":[off(),charge,off(),discharge,off(),charge,off()]},
                   allow_load_draft=True,**LIMITS)
    domain=DesulfationResearchDomain("fixture",15.,5.,1000.,2.,30.)
    scope=ScopeLimits(domain,2000.,5)
    ledger=BudgetLedger(BudgetPlan(BudgetIdentity("s","b",1,"step:mixed:1",r.digest),scope,
                  tuple(PhaseLimits(f"step:{n}",scope) for n in (1,3,5))),clock(0),"fixture both OFF")
    return r,ledger

def proposal(r,index,t,*,duration=90,epoch="fixture"):
    step=r.steps[index]
    a=propose_action(r,StepDecision(StepState(r.digest,index,0.),False,False,
                                      step["action"],dict(step["params"])))
    return ExposureReservation(a.action_id,f"step:{index}",clock(t,epoch),duration,15.,5.,"fixture")
def off_receipt(p,t):
    return OffSettlement(p.operation_id,clock(t),True,"fixture off "+p.phase_id)
def settle(l,p,t,**kwargs):
    return settle_mixed(l,off_receipt(p,t),**({"rd_off":True,"bw_off":True,"path_nonconducting":True}|kwargs))

CAP=DirectionLimits(1.,15.,1.,15.)

def test_gross_no_netting_and_no_refund():
    r,l=fixture()
    p=proposal(r,1,0)
    l=settle(reserve_mixed(l,r,p,CAP),p,10)
    a=project(l,r)
    assert a["charge"].ah>=.125 and a["discharge"].ah==0
    q=proposal(r,3,20)
    l=settle(reserve_mixed(l,r,q,CAP),q,30)
    b=project(l,r)
    assert a["charge"]==b["charge"] and b["discharge"].ah>=.125
    z=proposal(r,5,40)
    with pytest.raises(ValueError,match="direction budget"):
        reserve_mixed(l,r,z,replace(CAP,charge_ah=.25))
    l=reserve_mixed(l,r,z,CAP)
    assert project(l,r)["charge"].ah>=.25 and l.pending==z

@pytest.mark.parametrize("field",["rd_off","bw_off","path_nonconducting"])
def test_incomplete_off_is_unknown(field):
    r,l=fixture();p=proposal(r,1,0)
    l=settle(reserve_mixed(l,r,p,CAP),p,10,**{field:False})
    assert l.invalid_reason and project(l,r) is None
    with pytest.raises(ValueError):reserve_mixed(l,r,proposal(r,3,20),CAP)

@pytest.mark.parametrize("kind",["sequence","id","duration","voltage","current","epoch","mutated","missing_phase"])
def test_invalid_reservation(kind):
    r,l=fixture();p=proposal(r,1,0)
    if kind=="sequence":p=proposal(r,3,0)
    elif kind=="id":p=replace(p,operation_id="wrong")
    elif kind=="duration":p=replace(p,through_off_upper_s=60)
    elif kind=="voltage":p=replace(p,enforced_voltage_upper_v=14.)
    elif kind=="current":p=replace(p,enforced_current_upper_a=1.)
    elif kind=="epoch":p=proposal(r,1,0,epoch="other")
    elif kind=="mutated":r.steps[1]["params"]["voltage_v"]=14.3
    elif kind=="missing_phase":l=replace(l,plan=replace(l.plan,phases=l.plan.phases[:-1]))
    with pytest.raises(ValueError):reserve_mixed(l,r,p,CAP)

def test_total_limit_and_halt_still_owned_by_d08():
    r,l=fixture();p=proposal(r,1,0)
    l=settle(reserve_mixed(l,r,p,CAP),p,10)
    q=proposal(r,3,20)
    # Directional limits cannot overrule original program limit.
    scope=l.plan.program
    limited=replace(l,plan=replace(l.plan,program=replace(scope,domain=replace(scope.domain,max_ah=.25))))
    with pytest.raises(ValueError):reserve_mixed(limited,r,q,CAP)
    halted=halt_program(l,BudgetHalt("fixture"))
    with pytest.raises(ValueError):reserve_mixed(halted,r,q,CAP)
    pending=reserve_mixed(l,r,q,CAP)
    halted=halt_program(pending,BudgetHalt("fixture"))
    assert settle(halted,q,30).halt==halted.halt

def test_existing_sqlite_journal_projection(tmp_path,monkeypatch):
    # Deliberately exercise ONLY low-level nonreviewed storage on a disposable DB.
    # This does not bind directional caps or dual OFF proof atomically in production.
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=fixture();identity=l.plan.identity
        await create_budget(l)
        p=proposal(r,1,0)
        expected=reserve_mixed(l,r,p,CAP)
        rev,l=await reserve_budget(identity,0,p)
        assert l==expected
        receipt=off_receipt(p,10)
        expected=settle_mixed(l,receipt,rd_off=True,bw_off=True,path_nonconducting=True)
        rev,l=await settle_budget(identity,rev,receipt)
        assert l==expected
        q=proposal(r,3,20);expected=reserve_mixed(l,r,q,CAP)
        rev,l=await reserve_budget(identity,rev,q)
        assert l==expected
        assert await read_budget(identity)==(rev,l)
        assert project(l,r)["charge"].ah>=.125
        assert project(l,r)["discharge"].ah>=.125
        assert l.pending==q
    asyncio.run(run())
