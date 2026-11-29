"""D31 composition tests, NOT a production service coordinator.
All physics, elapsed bounds, admissions and feedback are synthetic.
Uses existing Runner, journal and D26 ExecutionPort/VirtualESP fixture.
"""
import asyncio,json
from dataclasses import replace
import pytest,database
from d26_paired_dryrun import Bench,Transport,Action,State,Path
from d19_bw600_emulator import ReviewedLoad
from d19_bw600_codec import Mode
from d27_load_recipe_test import off,load,parse
from d28_mixed_budget_test import fixture,proposal
from d28_mixed_budget import DirectionLimits,project
from d29_mixed_plan import MixedPlan
from d29_mixed_plan_test import dual
from d30_observation import Sample,Interval,summarize
from d30_assessment import capacity,compare_cycles,service_advice
from d30_2_pulse_features import response
from d30_2_pulse_test import A,B,P
from d30_2_probe_selection import Probe,choose
from d13_discharge_policy_offline import Facts,Limits,Exposure,decide,finalize,Reason,Result
from d18_service_contract import ServiceFacts,Service,CycleFacts,Cycle,Gain,adapt
from application.recovery_budget_store import create_budget,reserve_budget,settle_budget,read_budget
from runtime.charge.programs.recipe_runner import RunnerState,tick,confirm
from runtime.charge.programs.recipe_dispatch import ActionReceipt
from runtime.charge.strategy.recovery_budget_ledger import PhaseLimits

async def rest(b):
    # A finite test assertion sequence, not a retry policy or production driver.
    for _ in range(5):
        a=await b.step("REST")
        if a is Action.OPEN_PATH:b.observe_path()
        if a is Action.WAIT:break
    f=await b.facts()
    return f.fresh and f.rd is State.OFF and f.bw is State.OFF and f.path is Path.OPEN and f.nonconducting

async def energize(b,goal):
    for _ in range(4):
        a=await b.step(goal)
        if a in (Action.OPEN_PATH,Action.CLOSE_PATH):b.observe_path()
        if a in (Action.RD_ON,Action.BW_ON):return a
        if a is Action.HOLD:break
    return None

def mixed_candidate(steps):
    r=parse({"id":"scenario","version":1,"steps":steps})
    _,l=fixture()
    identity=replace(l.plan.identity,recipe_digest=r.digest,recipe_scope="step:scenario:1")
    m=MixedPlan(json.dumps({"id":r.recipe_id,"version":r.version,"steps":r.steps}),
                DirectionLimits(1,15,1,15),15.5,7.2)
    phases=tuple(PhaseLimits(f"step:{i}",l.plan.program) for i,s in enumerate(steps)
                 if s["action"] not in ("off","wait"))
    return r,replace(l,plan=replace(l.plan,identity=identity,phases=phases,mixed=m))

def profile(step):
    p=step["params"];mode,key={"load_cc":(Mode.CC,"target_a"),"load_cp":(Mode.CP,"target_w"),
                               "load_cr":(Mode.CR,"target_ohm")}[step["action"]]
    return ReviewedLoad(mode,p[key],p["cutoff_v"],p["upper_v"],p["current_upper_a"],
                        p["power_upper_w"],p["local_time_s"],p["probe_limit_c"],p["mos_limit_c"])

def timed_load(mode):
    s=load(mode);s["until"]={"after_seconds":60};del s["timeout_seconds"]
    return s

def charge():
    return {"action":"set","params":{"voltage_v":14.4,"current_a":2},"until":{"after_seconds":60}}

@pytest.mark.parametrize("facts,expected",[
    (ServiceFacts(function="ADEQUATE",need_charge=False),Service.USE),
    (ServiceFacts(mandatory_valid=False),Service.REVIEW),
    (ServiceFacts(unsafe=True,need_charge=True,normal_admitted=True),Service.SAFETY),
    (ServiceFacts(function="UNKNOWN"),Service.REVIEW)])
def test_initial_no_energization(facts,expected):
    b=Bench()
    assert service_advice(facts) is expected
    assert b.esp.rd.writes==[] and b.trace==[] and b.bw is State.OFF

def test_normal_charge_no_load():
    async def run():
        b=Bench()
        assert service_advice(ServiceFacts(need_charge=True,normal_admitted=True)) is Service.NORMAL
        assert await energize(b,"CHARGE") is Action.RD_ON
        assert await rest(b)
        assert b.esp.rd.writes==[(18,1),(18,0)] and "BW_ON" not in b.trace and "MODE" not in b.trace
        assert service_advice(ServiceFacts(function="ADEQUATE",need_charge=False)) is Service.USE
    asyncio.run(run())

@pytest.mark.parametrize("mode",["cc","cp","cr"])
@pytest.mark.parametrize("transport",list(Transport))
def test_bounded_recipe_journal_and_physical_fixture(tmp_path,monkeypatch,mode,transport):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        b=Bench(transport)
        assert service_advice(ServiceFacts(function="UNKNOWN",diagnostic_needed=True,diagnostic_admitted=True)) is Service.DIAG
        r,l=mixed_candidate([off(),timed_load(mode),off(),charge(),off()])
        identity=l.plan.identity
        rev,l=await create_budget(l)
        state=RunnerState(budget_identity=identity)
        # Exercise existing runner proposals, journal before ON, both OFF before
        # receipt. Charge voltage/current programming not modeled in this fixture.
        now=0
        for _ in range(6):
            t=tick(r,state,now_s=now,measurements={})
            if t.command is None:break
            cmd=t.command
            if cmd.operation=="off":
                assert await rest(b)
                if l.pending:
                    rev,l=await settle_budget(identity,rev,dual(l.pending,now))
                    assert l.invalid_reason is None
                state=confirm(t.state,ActionReceipt(cmd.action_id,True,True,True),confirmed_at_s=now)
                now+=1
            else:
                p=proposal(r,t.state.step.step_index,now,duration=90)
                assert p.operation_id==cmd.action_id
                rev,l=await reserve_budget(identity,rev,p)
                assert (await read_budget(identity))[1].pending==p
                if cmd.operation.startswith("load_"):
                    assert await b.configure(profile(r.steps[t.state.step.step_index]))
                    assert await energize(b,"DISCHARGE") is Action.BW_ON
                else:
                    assert await energize(b,"CHARGE") is Action.RD_ON
                state=confirm(t.state,ActionReceipt(cmd.action_id,True,True,False),confirmed_at_s=now)
                now+=60
        assert state.completed and not l.pending
        assert project(l,r)["charge"].ah>0 and project(l,r)["discharge"].ah>0
        assert await read_budget(identity)==(rev,l)
    asyncio.run(run())

def test_probe_then_reassessment():
    async def run():
        b=Bench()
        f=ServiceFacts(function="UNKNOWN",diagnostic_needed=True,diagnostic_admitted=True)
        assert service_advice(f) is Service.DIAG and not b.trace
        p=choose([Probe("fixture",3.6,60,90,5,13.2,60,True)],needed=True,safe=True,identity_known=True,
            preparation_known=True,remaining_ah=1,remaining_wh=15,remaining_wall_s=200,remaining_attempts=1,
            r_min_ohm=.005,u_error_v=.001,relative_u_error=.2,allowed_span_v=0,min_observable_duration_s=10)
        assert p is not None
        assert await b.configure() and await energize(b,"DISCHARGE") is Action.BW_ON
        # Synthetic load readings at the actual fixture target, not inferred from it.
        observed=[replace(x,sample=replace(x.sample,i=-3.6,u=12.564)) for x in B]
        feature=response(A,observed,**P)
        assert feature and feature.r_ohm==pytest.approx(.01)
        assert await rest(b)
        # R_eff does not create a functional diagnosis. External assessment
        # supplies independent charge need / function; no automatic MAIN.
        assert service_advice(replace(f,diagnostic_needed=False)) is Service.REVIEW
        assert service_advice(replace(f,function="ADEQUATE",need_charge=False)) is Service.USE
        assert b.esp.rd.writes==[]
    asyncio.run(run())

def test_missing_off_blocks_next(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        b=Bench();r,l=mixed_candidate([off(),timed_load("cc"),off(),charge(),off()])
        identity=l.plan.identity;await create_budget(l)
        p=proposal(r,1,1);rev,l=await reserve_budget(identity,0,p)
        assert await b.configure() and await energize(b,"DISCHARGE") is Action.BW_ON
        b.fail_bw_off=True
        assert not await rest(b)
        rev,l=await settle_budget(identity,rev,replace(dual(p,62),verified_off=False,dual=None))
        assert l.invalid_reason
        with pytest.raises(ValueError):await reserve_budget(identity,rev,proposal(r,3,63))
        assert b.esp.rd.writes==[]
    asyncio.run(run())

def test_feedback_and_outcome():
    # Pure analytical policy tests, not an implemented active setpoint update.
    assert adapt(mode="CAPACITY",unsafe=False,valid=True,off_latched=False,basis=True,bounded=True,next_target=2,current_target=3)=="OFF_INVALID_REFERENCE"
    assert adapt(mode="PARTIAL",unsafe=False,valid=True,off_latched=False,basis=True,bounded=True,next_target=2,current_target=3)=="REVIEWED_STEP"
    limits=Limits(3600,1800,3,40,6,80,10);e=Exposure(500,400,.5,6,True)
    d=decide(limits,e,Facts(early_protect=True))
    assert d.reason is Reason.EARLY
    assert decide(limits,e,Facts(),latched=d)==d
    assert finalize(d,off_proven=True,coverage_valid=True,post_stop_bounds_proven=True) is Result.PARTIAL
    # KTC comparison uses matched independent completed capacity observations.
    def cap(q,ref):
        # Matched 3A reference current, different duration to identical cutoff.
        duration=int(q*1200)
        points=[Sample("b","r",ref,"load","e","BW",t,t,12.-1.5*t/duration,-3.,True)
                for t in range(duration+1)]
        balance=summarize([Interval(a,b,True) for a,b in zip(points,points[1:])],
                          identity=("b","r",ref),start=0,end=duration,max_gap=1)
        end=decide(Limits(6500,6000,20,200,8,100,10),Exposure(duration,duration,balance.qout,balance.wout,True),Facts(endpoint=True))
        assert end.result is Result.CANDIDATE
        return capacity(balance,end,battery="b",revision="r",protocol="synthetic",reference=ref,error_ah=.01,off_proven=True,post_stop_bounds=True,method_valid=True)
    a,c=cap(3,"a"),cap(4,"c")
    f=CycleFacts(function="INSUFFICIENT",next_basis=True)
    assert compare_cycles(a,c,conditions_matched=True,min_gain=.1,min_loss=.1,facts=f)[2] is Cycle.NEXT
    assert compare_cycles(a,c,conditions_matched=True,min_gain=.1,min_loss=.1,facts=replace(f,function="ADEQUATE"))[2] is Cycle.USE
    assert compare_cycles(a,c,conditions_matched=False,min_gain=.1,min_loss=.1,facts=f)[0] is Gain.UNKNOWN
