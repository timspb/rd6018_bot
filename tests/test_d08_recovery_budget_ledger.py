"""Synthetic reservations; no hardware, no real clock/containment proof."""
import asyncio
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import aiosqlite
import database
from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,ScopeLimits,PhaseLimits,BudgetPlan,ElapsedBounds,
    ExposureReservation,OffSettlement,BudgetLedger,ProgramRetirement,
    assess_reservation,reserve_exposure,settle_exposure,
)
from application.recovery_budget_store import (
    create_budget,read_budget,reserve_budget,settle_budget,retire_budget,
)


def clock(t,epoch="synthetic-one",uncertainty=0.):
    return ElapsedBounds(epoch,t,t+uncertainty,"synthetic clock bound")


def fixture():
    identity=BudgetIdentity("session","battery",1,"native:fixture:1","synthetic-digest")
    domain=DesulfationResearchDomain("synthetic method",15.,2.,200.,.2,3.)
    phase=ScopeLimits(domain,240.,3)
    program=ScopeLimits(replace(domain,max_active_s=300.,max_ah=.3,max_wh=4.5),500.,5)
    return BudgetLedger(BudgetPlan(identity,program,(PhaseLimits("desulf",phase),
                        PhaseLimits("main",phase))),clock(0),"synthetic verified initial OFF")


def proposal(name="one",phase="desulf",t=0.,duration=30.,u=15.,i=2.,epoch="synthetic-one"):
    return ExposureReservation(name,phase,clock(t,epoch),duration,u,i,"synthetic enforced bounds")


def off(name,t,epoch="synthetic-one",verified=True):
    return OffSettlement(name,clock(t,epoch),verified,"synthetic OFF readback:"+name)


class LedgerTests(unittest.TestCase):
    def test_precharge_both_scopes_without_refund_and_no_reset_on_phase_return(self):
        ledger=fixture()
        ledger=reserve_exposure(ledger,proposal())
        self.assertEqual(ledger.pending.operation_id,"one")
        self.assertGreaterEqual(ledger.reserved_program_s,30.)
        ledger=settle_exposure(ledger,off("one",5.))
        pair=assess_reservation(ledger,proposal("two","main",10.,i=1.))
        self.assertEqual(pair.phase.reserved_attempts,0)
        self.assertEqual(pair.program.reserved_attempts,1)
        self.assertGreaterEqual(pair.program.assess().charged_upper_ah,60/3600)
        ledger=settle_exposure(reserve_exposure(ledger,proposal("two","main",10.)),off("two",20.))
        pair=assess_reservation(ledger,proposal("three",t=50.,i=1.))
        self.assertEqual(pair.phase.reserved_attempts,1)
        self.assertEqual(pair.program.reserved_attempts,2)
        self.assertGreaterEqual(pair.phase.exposure.potential_on_upper_s,30.)
        self.assertGreaterEqual(pair.program.exposure.potential_on_upper_s,60.)
    def test_no_new_command_pending_or_unknown_off(self):
        ledger=reserve_exposure(fixture(),proposal())
        with self.assertRaises(ValueError):reserve_exposure(ledger,proposal("two",t=10.))
        for settlement in (off("one",10.,verified=False),OffSettlement("one",None,True,"off"),
                           off("one",10.,epoch="restarted"),off("one",31.)):
            invalid=settle_exposure(ledger,settlement)
            self.assertIsNotNone(invalid.invalid_reason)
            self.assertIsNone(invalid.reserved_program_s)
            with self.assertRaises(ValueError):reserve_exposure(invalid,proposal("two",t=50.))
        with self.assertRaises(ValueError):settle_exposure(ledger,off("wrong",10.))
    def test_restart_replay_and_invalid_bounds_refused(self):
        ledger=settle_exposure(reserve_exposure(fixture(),proposal()),off("one",10.))
        for p in (proposal("one",t=20.),proposal("two",t=9.),
                  proposal("two",t=20.,epoch="restarted"),proposal("two","unknown",20.),
                  proposal("two",t=20.,u=16.)):
            with self.assertRaises(ValueError):reserve_exposure(ledger,p)
        with self.assertRaises(ValueError):clock(float("nan"))
        with self.assertRaises(ValueError):proposal(duration=float("inf"))
    def test_wall_includes_off_pause_and_limits_both_scopes(self):
        ledger=settle_exposure(reserve_exposure(fixture(),proposal()),off("one",5.))
        with self.assertRaises(ValueError):reserve_exposure(ledger,proposal("two",t=220.))
        with self.assertRaises(ValueError):reserve_exposure(ledger,proposal("two","main",480.))
        base=fixture()
        for side in ("phase","program"):
            for field,value in (("max_active_s",30.),("max_ah",30*2/3600),("max_wh",30*15*2/3600)):
                with self.subTest(side=side,field=field):
                    p=base.plan
                    if side=="phase":
                        phase=p.phases[0];scope=phase.limits
                        phase=replace(phase,limits=replace(scope,domain=replace(scope.domain,**{field:value})))
                        p=replace(p,phases=(phase,p.phases[1]))
                    else:
                        p=replace(p,program=replace(p.program,domain=replace(p.program.domain,**{field:value})))
                    with self.assertRaises(ValueError):reserve_exposure(replace(base,plan=p),proposal())
    def test_phase_and_program_attempt_reservations_independent(self):
        base=fixture()
        p=base.plan
        phase=replace(p.phases[0],limits=replace(p.phases[0].limits,max_attempts=1))
        ledger=replace(base,plan=replace(p,phases=(phase,p.phases[1]),program=replace(p.program,max_attempts=2)))
        ledger=settle_exposure(reserve_exposure(ledger,proposal()),off("one",10.))
        with self.assertRaises(ValueError):reserve_exposure(ledger,proposal("two",t=20.))
        ledger=settle_exposure(reserve_exposure(ledger,proposal("two","main",20.)),off("two",30.))
        with self.assertRaises(ValueError):reserve_exposure(ledger,proposal("three","main",40.))


class StoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.tmp.name)/"existing.db")
        self.ledger=fixture()
        self.id=self.ledger.plan.identity
    async def asyncTearDown(self):
        database.DB_PATH=self.old
        self.tmp.cleanup()
    async def test_durable_pending_and_settlement_after_reopen(self):
        await create_budget(self.ledger)
        rev,pending=await reserve_budget(self.id,0,proposal())
        self.assertEqual(rev,1)
        self.assertEqual(await read_budget(self.id),(rev,pending))
        with self.assertRaises(ValueError):await reserve_budget(self.id,rev,proposal("two",t=20.))
        rev,closed=await settle_budget(self.id,rev,off("one",10.))
        self.assertEqual(await read_budget(self.id),(rev,closed))
        with self.assertRaises(ValueError):await reserve_budget(self.id,rev,proposal("two",t=20.,epoch="new-process"))
        with self.assertRaises(ValueError):await read_budget(replace(self.id,recipe_digest="different"))
        with self.assertRaises(ValueError):await create_budget(self.ledger)
        new=replace(self.ledger,plan=replace(self.ledger.plan,identity=replace(self.id,session_id="new-session")))
        with self.assertRaises(ValueError):await create_budget(new)
    async def test_revision_conflict_one_reservation_and_unknown_settlement_persists(self):
        await create_budget(self.ledger)
        results=await asyncio.gather(reserve_budget(self.id,0,proposal("one")),
                        reserve_budget(self.id,0,proposal("two")),return_exceptions=True)
        self.assertEqual(sum(isinstance(r,tuple) for r in results),1)
        rev,state=await read_budget(self.id)
        self.assertEqual(rev,1)
        rev,state=await settle_budget(self.id,rev,OffSettlement(state.pending.operation_id,None,False,""))
        self.assertEqual(await read_budget(self.id),(rev,state))
        self.assertIsNone(state.reserved_program_s)
        with self.assertRaises(ValueError):await reserve_budget(self.id,rev,proposal("three",t=40.))
    async def test_new_review_cannot_reset_unretired_budget(self):
        await create_budget(self.ledger)
        await reserve_budget(self.id,0,proposal())
        new=replace(self.ledger,plan=replace(self.ledger.plan,identity=replace(
            self.id,session_id="new-session",review_id=2)))
        with self.assertRaises(ValueError):await create_budget(new)
        with self.assertRaises(ValueError):ProgramRetirement("stop",False,"")
        rev,retired=await retire_budget(self.id,1,ProgramRetirement(
            "terminal unknown exposure",True,"synthetic independent OFF"))
        self.assertIsNone(retired.reserved_program_s)
        self.assertIsNotNone(retired.retirement)
        self.assertEqual(await read_budget(self.id),(rev,retired))
        with self.assertRaises(ValueError):await reserve_budget(self.id,rev,proposal("two",t=50.))
        with self.assertRaises(ValueError):await settle_budget(self.id,rev,off("one",10.))
        # A different session alone cannot re-use the same review.
        with self.assertRaises(aiosqlite.IntegrityError):
            await create_budget(replace(new,plan=replace(new.plan,identity=replace(
                new.plan.identity,review_id=1))))
        await create_budget(new)

    async def test_missing_revision_does_not_reconstruct_zero(self):
        await create_budget(self.ledger)
        await reserve_budget(self.id,0,proposal())
        async with aiosqlite.connect(database.DB_PATH) as db:
            await db.execute("UPDATE recovery_budget_revisions SET revision=2 WHERE revision=1")
            await db.commit()
        with self.assertRaises(ValueError):await read_budget(self.id)

    async def test_halt_preserves_off_settlement_and_refuses_future_exposure(self):
        from application.recovery_budget_store import halt_budget
        from runtime.charge.strategy.recovery_budget_ledger import BudgetHalt
        await create_budget(self.ledger)
        rev,pending=await reserve_budget(self.id,0,proposal())
        rev,halted=await halt_budget(self.id,rev,BudgetHalt("monitor clock lost"))
        self.assertEqual(halted.pending,pending.pending)
        self.assertEqual(await read_budget(self.id),(rev,halted))
        rev,closed=await settle_budget(self.id,rev,off("one",10.))
        self.assertIsNone(closed.invalid_reason)
        self.assertIsNone(closed.pending)
        self.assertEqual(closed.halt,halted.halt)
        self.assertEqual(await read_budget(self.id),(rev,closed))
        with self.assertRaises(ValueError):
            await reserve_budget(self.id,rev,proposal("next","main",20.))
