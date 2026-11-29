"""D29 transaction tests on disposable DB and patched snapshot only."""
import asyncio,json
from dataclasses import replace,asdict
import aiosqlite,pytest,database
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan,reviewed_budget_from_document
from runtime.charge.strategy.recovery_budget_ledger import ProgramRetirement
from application.recovery_budget_store import create_budget,reserve_budget,settle_budget,read_budget,retire_budget
from d28_mixed_budget import DirectionLimits,project
from d28_mixed_budget_test import fixture,proposal,off_receipt
from d29_mixed_plan import MixedPlan,DualOff

def candidate(limits=DirectionLimits(.20,5.,.20,5.)):
    r,l=fixture()
    m=MixedPlan(json.dumps({"id":r.recipe_id,"version":r.version,"steps":r.steps}),limits,15.5,7.2)
    return r,replace(l,plan=replace(l.plan,mixed=m))

def dual(p,t):
    return replace(off_receipt(p,t),receipt_key="request:"+p.phase_id,
                   request_started_elapsed_s=t-1,
                   dual=DualOff(p.operation_id,"rd:"+p.phase_id,"bw:"+p.phase_id,
                                "path:"+p.phase_id,"fixture",t-1,t))

def test_review_serialization():
    r,l=candidate()
    p=ReviewedBudgetPlan(r.digest,l.plan.program,l.plan.phases,("step:1",),"fixture",l.plan.mixed)
    assert reviewed_budget_from_document(json.loads(json.dumps(asdict(p))))==p
    assert p.bind(l.plan.identity)==l.plan
    doc=asdict(p);doc["phases"]=list(doc["phases"]);doc["desulfation_phase_ids"]=list(doc["desulfation_phase_ids"])
    doc.pop("mixed")
    assert reviewed_budget_from_document(doc).mixed is None

def test_caps_atomic_and_no_caller_override(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=candidate();id=l.plan.identity
        rev,_=await create_budget(l)
        p=proposal(r,1,0)
        rev,l=await reserve_budget(id,rev,p)
        rev,l=await settle_budget(id,rev,dual(p,10))
        assert l.invalid_reason is None
        q=proposal(r,3,20)
        rev,l=await reserve_budget(id,rev,q)
        rev,l=await settle_budget(id,rev,dual(q,30))
        z=proposal(r,5,40)
        with pytest.raises(ValueError,match="direction budget"):
            await reserve_budget(id,rev,z)
        assert await read_budget(id)==(rev,l)
        assert project(l,r)["charge"].ah>=.125
        assert project(l,r)["discharge"].ah>=.125
        assert l.plan.mixed.limits.charge_ah==.20
        with pytest.raises(ValueError,match="mixed retirement"):
            await retire_budget(id,rev,ProgramRetirement("fixture",True,"rd only"))
        assert await read_budget(id)==(rev,l)
    asyncio.run(run())

@pytest.mark.parametrize("kind",["missing","wrong_operation","wrong_epoch","old_request","late_observation","duplicate_ref","missing_ref"])
def test_dual_off_required(tmp_path,monkeypatch,kind):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=candidate();id=l.plan.identity
        await create_budget(l)
        p=proposal(r,1,2)
        rev,l=await reserve_budget(id,0,p)
        s=dual(p,10)
        if kind=="missing":s=replace(s,dual=None)
        elif kind=="wrong_operation":s=replace(s,dual=replace(s.dual,operation_id="wrong"))
        elif kind=="wrong_epoch":s=replace(s,dual=replace(s.dual,process_epoch="new"))
        elif kind=="old_request":s=replace(s,request_started_elapsed_s=1,dual=replace(s.dual,request_started_s=1))
        elif kind=="late_observation":s=replace(s,dual=replace(s.dual,observed_upper_s=11))
        elif kind=="duplicate_ref":s=replace(s,dual=replace(s.dual,bw_reference=s.dual.rd_reference))
        elif kind=="missing_ref":s=replace(s,dual=replace(s.dual,path_reference=""))
        # Existing settlement rejects negative request timestamps at construction.
        rev,l=await settle_budget(id,rev,s)
        assert l.invalid_reason and project(l,r) is None
        assert await read_budget(id)==(rev,l)
        with pytest.raises(ValueError):await reserve_budget(id,rev,proposal(r,3,20))
    asyncio.run(run())

def test_replayed_branch_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=candidate();id=l.plan.identity
        await create_budget(l);p=proposal(r,1,0);q=proposal(r,3,20)
        rev,l=await reserve_budget(id,0,p)
        s=dual(p,10);rev,l=await settle_budget(id,rev,s)
        rev,l=await reserve_budget(id,rev,q)
        t=dual(q,30);t=replace(t,dual=replace(t.dual,bw_reference=s.dual.bw_reference))
        rev,l=await settle_budget(id,rev,t)
        assert l.invalid_reason and await read_budget(id)==(rev,l)
    asyncio.run(run())

def test_concurrent_revision_and_replay(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=candidate();id=l.plan.identity;await create_budget(l)
        p=proposal(r,1,0)
        results=await asyncio.gather(reserve_budget(id,0,p),reserve_budget(id,0,p),return_exceptions=True)
        assert sum(isinstance(x,tuple) for x in results)==1
        rev,l=await read_budget(id);assert rev==1 and l.pending==p
        # In a corrupted/replayed history, the same operation cannot be accepted twice.
        async with aiosqlite.connect(database.DB_PATH) as db:
            await db.execute("INSERT INTO recovery_budget_revisions SELECT session_id,2,battery_id,review_id,event,payload FROM recovery_budget_revisions WHERE revision=1")
            await db.commit()
        with pytest.raises(ValueError):await read_budget(id)
    asyncio.run(run())

def test_legacy_begin_without_mixed_field(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"DB_PATH",str(tmp_path/"existing.db"))
    async def run():
        r,l=fixture();id=l.plan.identity;await create_budget(l)
        doc=asdict(l);doc["plan"].pop("mixed")
        async with aiosqlite.connect(database.DB_PATH) as db:
            await db.execute("UPDATE recovery_budget_revisions SET payload=? WHERE revision=0",(json.dumps(doc),))
            await db.commit()
        assert await read_budget(id)==(0,l)
        p=proposal(r,1,0)
        rev,l=await reserve_budget(id,0,p)
        rev,l=await settle_budget(id,rev,off_receipt(p,10))
        assert not l.invalid_reason
    asyncio.run(run())
