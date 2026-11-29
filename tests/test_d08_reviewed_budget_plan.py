"""Complete documented program limits, no hardware authorization."""
import unittest
from dataclasses import replace,asdict
import json
import tempfile
from pathlib import Path
import database
from battery_registry import init_battery_registry,upsert_battery,record_service_review,latest_service_review
from pb_domain import BatteryIdentity,BatteryChemistry,BatteryCondition,BatteryLifecycle,ChargeIntent
from runtime.charge.evidence.service_assessment import (
    SessionServiceReview,ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan,reviewed_budget_from_document
from runtime.charge.strategy.recovery_budget_ledger import PhaseLimits
from runtime.charge.programs.recipe_schema import parse_recipe
from application.recovery_budget_binding import check_budget_binding
from application.start_service_review import review_automatic_start
from tests.test_d08_recovery_budget_ledger import fixture,clock,proposal,off
from application.recovery_budget_store import (
    create_reviewed_budget,reserve_reviewed_budget,read_budget,settle_budget,reserve_budget,
)
from runtime.charge.strategy.recovery_budget_ledger import BudgetLedger


class ReviewedPlanTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.tmp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.tmp.name)/"review.db")
        await init_battery_registry()
        self.battery=BatteryIdentity("battery",BatteryChemistry.EFB,100.,"synthetic","fixture")
        await upsert_battery(self.battery,BatteryLifecycle(),updated_at=100.)
        self.recipe=parse_recipe({"id":"fixture","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.5,"current_a":1.},"until":{"after_seconds":10}},
            {"action":"off","params":{},"until":{"after_seconds":5}},
            {"action":"set","params":{"voltage_v":14.6,"current_a":1.},"until":{"after_seconds":10}},
            {"action":"off","params":{},"until":{"after_seconds":5}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        base=fixture().plan
        self.reviewed=ReviewedBudgetPlan(self.recipe.digest,base.program,
               (PhaseLimits("step:0",base.phases[0].limits),PhaseLimits("step:2",base.phases[1].limits)),
               ("step:0",),"synthetic complete plan")
        self.evidence=ServiceReviewEvidence(FunctionalAssessment.INSUFFICIENT,"confirmed_loss",False,
               "load","history","method","synthetic method","inspection",
               base.phases[0].limits.domain,self.reviewed)
    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.tmp.cleanup()
    async def test_roundtrip_current_registry_and_binding(self):
        rid=await record_service_review("battery",intent=ChargeIntent.RECOVERY,recipe_scope="step:fixture:1",
                    evidence=self.evidence,reviewed_at=200.)
        await database.close_db()
        record=await latest_service_review("battery")
        self.assertEqual(record.evidence,self.evidence)
        identity=replace(fixture().plan.identity,review_id=rid,recipe_scope="step:fixture:1",
                         recipe_digest=self.recipe.digest)
        plan=self.reviewed.bind(identity)
        binding=SessionServiceReview(rid,identity.session_id,"battery","recovery","step:fixture:1")
        result=await check_budget_binding(plan,session_review=binding,
                                          selected_recipe=self.recipe,selected_native=None)
        self.assertTrue(result.valid,result.reason)
        gate=await review_automatic_start(profile="EFB",capacity_ah=100.,battery_id="battery",
                     intent=ChargeIntent.RECOVERY,condition=BatteryCondition.UNKNOWN,scope="step:fixture:1")
        self.assertFalse(gate.allowed)
        self.assertEqual(gate.detail,"numeric_domain_budget_not_executable")
        await upsert_battery(self.battery,BatteryLifecycle(),updated_at=201.)
        self.assertFalse((await check_budget_binding(plan,session_review=binding,
                    selected_recipe=self.recipe,selected_native=None)).valid)
    async def test_complete_plan_does_not_replace_missing_desulf_domain(self):
        with self.assertRaises(ValueError):
            replace(self.evidence,desulfation_domain=None)
        with self.assertRaises(ValueError):
            replace(self.evidence,desulfation_domain=replace(self.evidence.desulfation_domain,max_ah=.1))
        with self.assertRaises(ValueError):
            replace(self.reviewed,recipe_digest="bad")
        with self.assertRaises(ValueError):
            replace(self.reviewed,desulfation_phase_ids=("absent",))
        self.assertEqual(reviewed_budget_from_document(json.loads(json.dumps(asdict(self.reviewed)))),self.reviewed)

    def action_id(self,index):
        from runtime.charge.programs.recipe_dispatch import propose_action
        from runtime.charge.programs.recipe_engine import StepDecision,StepState
        return propose_action(self.recipe,StepDecision(
            StepState(self.recipe.digest,index,0.),False,False,"set",
            dict(self.recipe.steps[index]["params"]))).action_id

    async def test_current_review_is_rechecked_in_durable_reservation_transaction(self):
        rid=await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=self.evidence,reviewed_at=200.)
        identity=replace(fixture().plan.identity,review_id=rid,recipe_scope="step:fixture:1",
                         recipe_digest=self.recipe.digest)
        plan=self.reviewed.bind(identity)
        binding=SessionServiceReview(rid,identity.session_id,"battery","recovery","step:fixture:1")
        ledger=BudgetLedger(plan,clock(0),"synthetic pre-exposure OFF")
        args=dict(session_review=binding,selected_recipe=self.recipe)
        with self.assertRaisesRegex(ValueError,"differs_from_review"):
            await create_reviewed_budget(replace(ledger,plan=replace(plan,program=replace(
                 plan.program,max_wall_s=plan.program.max_wall_s+1))),**args)
        _,created=await create_reviewed_budget(ledger,**args)
        self.assertTrue(created.reviewed)
        with self.assertRaisesRegex(ValueError,"preserve reviewed ledger mode"):
            await reserve_budget(identity,0,proposal(self.action_id(0),phase="step:0"))
        for invalid,reason in (
            (proposal(phase="step:2"),"budget_step_sequence_mismatch"),
            (proposal(phase="step:0"),"budget_action_identity_mismatch"),
            (proposal(self.action_id(0),phase="step:0",u=14.),"budget_enforced_bound_below_recipe_target"),
            (proposal(self.action_id(0),phase="step:0",i=.5),"budget_enforced_bound_below_recipe_target"),
            (proposal(self.action_id(0),phase="step:0",duration=10.),"budget_reservation_omits_step_or_off_margin"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError,reason):
                await reserve_reviewed_budget(identity,0,invalid,**args)
            self.assertEqual(await read_budget(identity),(0,created))
        rev,pending=await reserve_reviewed_budget(identity,0,proposal(self.action_id(0),phase="step:0"),**args)
        self.assertEqual(rev,1)
        self.assertEqual(await read_budget(identity),(rev,pending))
        # A newer assessment never prevents recording containment OFF.
        await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=replace(self.evidence,dangerous_defect=True),
             reviewed_at=201.)
        from application.recovery_budget_off_evidence import record_budget_off
        from runtime.output.command_receipt import OutputCommandReceipt
        rev,closed=await record_budget_off(identity,rev,operation_id=self.action_id(0),
            receipt=OutputCommandReceipt("off-1",False,"APPLIED",0,3.,2,"raw"),
            native_report=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok","connection_generation":2,
                    "subscription_timestamp_monotonic":4.,"device_id":0,"key":10}),
            request_started_monotonic=2.,observed_monotonic=5.,origin_monotonic=0.,elapsed=clock(5.))
        self.assertIsNone(closed.invalid_reason)
        self.assertEqual(rev,2)
        with self.assertRaisesRegex(ValueError,"budget_review_not_current"):
            await reserve_reviewed_budget(identity,rev,proposal(self.action_id(2),"step:2",10.),**args)
        self.assertEqual(await read_budget(identity),(rev,closed))

    async def test_second_set_only_after_settlement_and_no_replay(self):
        from application.recovery_budget_off_evidence import record_budget_off
        from runtime.output.command_receipt import OutputCommandReceipt
        rid=await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=self.evidence,reviewed_at=200.)
        identity=replace(fixture().plan.identity,review_id=rid,recipe_scope="step:fixture:1",
                         recipe_digest=self.recipe.digest)
        plan=self.reviewed.bind(identity)
        binding=SessionServiceReview(rid,identity.session_id,"battery","recovery","step:fixture:1")
        args=dict(session_review=binding,selected_recipe=self.recipe)
        await create_reviewed_budget(BudgetLedger(plan,clock(0),"synthetic initial OFF"),**args)
        await reserve_reviewed_budget(identity,0,proposal(self.action_id(0),phase="step:0"),**args)
        with self.assertRaises(ValueError):
            await reserve_reviewed_budget(identity,1,proposal(self.action_id(2),"step:2",10.),**args)
        rev,closed=await record_budget_off(identity,1,operation_id=self.action_id(0),
            receipt=OutputCommandReceipt("off-1",False,"APPLIED",0,3.,2,"raw"),
            native_report=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok","connection_generation":2,
                    "subscription_timestamp_monotonic":4.,"device_id":0,"key":10}),
            request_started_monotonic=2.,observed_monotonic=5.,origin_monotonic=0.,elapsed=clock(5.))
        self.assertIsNone(closed.invalid_reason)
        with self.assertRaisesRegex(ValueError,"budget_step_sequence_mismatch"):
            await reserve_reviewed_budget(identity,rev,proposal("new-id","step:0",10.),**args)
        rev,pending=await reserve_reviewed_budget(identity,rev,proposal(self.action_id(2),"step:2",10.),**args)
        self.assertEqual(rev,3)
        self.assertEqual(pending.pending.phase_id,"step:2")
        self.assertGreaterEqual(pending.reserved_program_s,60.)

    async def test_runner_pending_action_reserves_exact_durable_identity(self):
        from application.recovery_budget_action import reserve_pending_set
        from application.recipe_session_lifecycle import RecipeSession
        from application.recipe_execution_adapter import RecipeExecutionIdentity
        from runtime.charge.programs.recipe_runner import tick
        from runtime.charge.programs.recipe_runner_store import save_runner,load_runner
        rid=await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=self.evidence,reviewed_at=200.)
        identity=replace(fixture().plan.identity,review_id=rid,recipe_scope="step:fixture:1",
                         recipe_digest=self.recipe.digest)
        plan=self.reviewed.bind(identity)
        binding=SessionServiceReview(rid,identity.session_id,"battery","recovery","step:fixture:1")
        await create_reviewed_budget(BudgetLedger(plan,clock(0),"synthetic initial OFF"),
                                    session_review=binding,selected_recipe=self.recipe)
        session=RecipeSession(self.recipe,RecipeExecutionIdentity(identity.session_id,"trace"))
        result=tick(session.recipe,session.state,now_s=100.,measurements={})
        path=Path(self.tmp.name)/"runner.json"
        save_runner(path,self.recipe,result.state)
        pending_session=replace(session,state=load_runner(path,self.recipe))
        args=dict(session=pending_session,pending=result.command,identity=identity,
                  expected_revision=0,session_review=binding,state_path=path,elapsed=clock(0),
                  through_off_upper_s=30.,enforced_voltage_upper_v=15.,
                  enforced_current_upper_a=2.,bounds_reference="synthetic containment")
        for changes in (
            dict(session=session),
            dict(session=replace(pending_session,restored_inactive=True)),
            dict(pending=replace(result.command,action_id="other")),
            dict(pending=replace(result.command,parameters={"voltage_v":14.9,"current_a":1.})),
            dict(identity=replace(identity,session_id="other")),
        ):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                await reserve_pending_set(**{**args,**changes})
            self.assertEqual((await read_budget(identity))[0],0)
        save_runner(path,self.recipe,session.state)
        with self.assertRaisesRegex(ValueError,"durable_state_mismatch"):
            await reserve_pending_set(**args)
        self.assertEqual((await read_budget(identity))[0],0)
        save_runner(path,self.recipe,result.state)
        rev,ledger=await reserve_pending_set(**args)
        self.assertEqual(rev,1)
        self.assertEqual(ledger.pending.operation_id,result.command.action_id)
        self.assertEqual(ledger.pending.phase_id,"step:0")
        self.assertEqual(await read_budget(identity),(rev,ledger))
        self.assertEqual(load_runner(path,self.recipe).pending,result.command)
        with self.assertRaises(ValueError):
            await reserve_pending_set(**args)

    async def test_existing_runner_reserve_set_off_settle_order(self):
        from application.recovery_budget_runner import ReviewedRecipeBudget,StepContainmentBounds,ObservedOff
        from application.recipe_session_lifecycle import RecipeSession,advance_durable_recipe_session
        from application.recipe_execution_adapter import RecipeExecutionIdentity
        from application.execution_intent.models import SafetyContext
        from runtime.output.command_receipt import OutputCommandReceipt
        from runtime.charge.programs.recipe_runner_store import load_runner
        from types import SimpleNamespace
        rid=await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=self.evidence,reviewed_at=200.)
        identity=replace(fixture().plan.identity,review_id=rid,recipe_scope="step:fixture:1",
                         recipe_digest=self.recipe.digest)
        binding=SessionServiceReview(rid,identity.session_id,"battery","recovery","step:fixture:1")
        await create_reviewed_budget(BudgetLedger(self.reviewed.bind(identity),clock(0),"synthetic initial OFF"),
                                    session_review=binding,selected_recipe=self.recipe)
        path=Path(self.tmp.name)/"runner-integration.json"
        events=[]
        outer=self
        class Port:
            async def read_live(self):
                return {"switch":"off"}
            async def enable(self,intent,**kwargs):
                rev,ledger=await read_budget(identity)
                pending=load_runner(path,outer.recipe).pending
                outer.assertEqual(ledger.pending.operation_id,pending.action_id)
                outer.assertEqual(intent.source_decision_id,pending.action_id)
                events.append("SET")
                return SimpleNamespace(accepted=True,verified=True)
            async def disable(self,intent,**kwargs):
                rev,ledger=await read_budget(identity)
                outer.assertIsNotNone(ledger.pending)
                events.append("OFF")
                callback=kwargs.get("on_verified_off_observed")
                if callback is not None and len(events)==2:
                    from application.verified_off_observation import VerifiedOffObservation
                    data=off_observation(None)
                    callback(VerifiedOffObservation(data.receipt,data.native_report,
                        data.request_started_monotonic,data.observed_monotonic))
                return SimpleNamespace(accepted=True,verified=True)
        elapsed=[0.]
        def bounds(pending):
            return StepContainmentBounds(clock(elapsed[0]),30.,15.,2.,"synthetic enforced bounds")
        def off_observation(receipt):
            return ObservedOff(OutputCommandReceipt("off-1",False,"APPLIED",0,11.,2,"raw"),
                (0,{"source":"esp_native_api","source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok","connection_generation":2,
                    "subscription_timestamp_monotonic":12.,"device_id":0,"key":10}),
                10.,13.,0.,clock(13.))
        budget=ReviewedRecipeBudget(identity,binding,bounds,off_observation,
                                    monitor_bounds=lambda:(clock(elapsed[0]),2.),
                                    off_clock=lambda observed:(0.,clock(observed)))
        port=Port()
        session=RecipeSession(self.recipe,RecipeExecutionIdentity(identity.session_id,"trace"))
        async def tick_at(session,t,ctx=budget):
            return await advance_durable_recipe_session(session,port=port,now_s=t,
                measurements={},safety_context=SafetyContext(),recipe_voltage_ceiling_v=15.5,
                state_path=path,journal_path=Path(self.tmp.name)/"recipe-integration.jsonl",
                reviewed_budget=ctx)
        # Missing bounds must leave the write-ahead record, but no
        # exposure reservation and no hardware command. Use a separate
        # runner path: the uncertain pending file cannot be replayed.
        rejected_path=Path(self.tmp.name)/"rejected-runner.json"
        with self.assertRaisesRegex(ValueError,"containment bounds unavailable"):
            await advance_durable_recipe_session(session,port=port,now_s=100.,
                measurements={},safety_context=SafetyContext(),recipe_voltage_ceiling_v=15.5,
                state_path=rejected_path,journal_path=Path(self.tmp.name)/"rejected-recipe.jsonl",
                reviewed_budget=replace(budget,bounds_for=lambda _pending:None))
        self.assertEqual(events,[])
        self.assertEqual((await read_budget(identity))[0],0)
        self.assertIsNotNone(load_runner(rejected_path,self.recipe).pending)
        session,_=await tick_at(session,100.)
        self.assertEqual(events,["SET"])
        self.assertEqual((await read_budget(identity))[0],1)
        self.assertEqual(session.state.budget_identity,identity)
        self.assertEqual(load_runner(path,self.recipe).budget_identity,identity)
        with self.assertRaisesRegex(ValueError,"reviewed_budget_context_missing"):
            await tick_at(session,101.,None)
        with self.assertRaisesRegex(ValueError,"reviewed_budget_context_mismatch"):
            await tick_at(session,101.,replace(budget,identity=replace(identity,review_id=rid+1)))
        # Neither an unbound session object nor a new review can replace the
        # already-written budget marker.
        with self.assertRaisesRegex(RuntimeError,"durable record"):
            await tick_at(replace(session,state=replace(session.state,budget_identity=None)),101.,None)
        self.assertEqual(events,["SET"])
        self.assertEqual((await read_budget(identity))[0],1)
        elapsed[0]=5.
        session,_=await tick_at(session,105.)
        self.assertEqual(events,["SET"])
        # OFF does not depend on a monitoring provider.
        session,_=await tick_at(session,110.,replace(budget,monitor_bounds=None))
        self.assertEqual(events,["SET","OFF"])
        rev,ledger=await read_budget(identity)
        self.assertEqual(rev,2)
        self.assertIsNone(ledger.pending)
        self.assertIsNone(ledger.invalid_reason)
        elapsed[0]=15.
        session,_=await tick_at(session,115.)
        self.assertEqual(events,["SET","OFF","SET"])
        self.assertGreaterEqual((await read_budget(identity))[1].reserved_program_s,60.)
        elapsed[0]=44.
        with self.assertRaisesRegex(ValueError,"budget_containment_deadline"):
            await tick_at(session,120.)
        rev,halted=await read_budget(identity)
        self.assertIsNotNone(halted.halt)
        self.assertIsNotNone(halted.pending)
        elapsed[0]=20.
        with self.assertRaisesRegex(ValueError,"budget_program_halted"):
            await tick_at(session,120.)
        self.assertEqual((await read_budget(identity))[0],rev)
        self.assertEqual(events,["SET","OFF","SET"])
        # The OFF operation must happen even when its proof provider is absent.
        with self.assertRaisesRegex(ValueError,"unknown_exposure_or_off"):
            await tick_at(session,125.)
        self.assertEqual(events,["SET","OFF","SET","OFF"])
        self.assertIsNotNone((await read_budget(identity))[1].invalid_reason)
        self.assertIsNotNone(load_runner(path,self.recipe).pending)
