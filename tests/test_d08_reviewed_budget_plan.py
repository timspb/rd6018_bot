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
            await reserve_budget(identity,0,proposal(phase="step:0"))
        for invalid,reason in (
            (proposal(phase="step:2"),"budget_step_sequence_mismatch"),
            (proposal(phase="step:0",u=14.),"budget_enforced_bound_below_recipe_target"),
            (proposal(phase="step:0",i=.5),"budget_enforced_bound_below_recipe_target"),
            (proposal(phase="step:0",duration=10.),"budget_reservation_omits_step_or_off_margin"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError,reason):
                await reserve_reviewed_budget(identity,0,invalid,**args)
            self.assertEqual(await read_budget(identity),(0,created))
        rev,pending=await reserve_reviewed_budget(identity,0,proposal(phase="step:0"),**args)
        self.assertEqual(rev,1)
        self.assertEqual(await read_budget(identity),(rev,pending))
        # A newer assessment never prevents recording containment OFF.
        await record_service_review("battery",intent=ChargeIntent.RECOVERY,
             recipe_scope="step:fixture:1",evidence=replace(self.evidence,dangerous_defect=True),
             reviewed_at=201.)
        from application.recovery_budget_off_evidence import record_budget_off
        from runtime.output.command_receipt import OutputCommandReceipt
        rev,closed=await record_budget_off(identity,rev,operation_id="one",
            receipt=OutputCommandReceipt("off-1",False,"APPLIED",0,3.,2,"raw"),
            native_report=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok","connection_generation":2,
                    "subscription_timestamp_monotonic":4.,"device_id":0,"key":10}),
            request_started_monotonic=2.,observed_monotonic=5.,origin_monotonic=0.,elapsed=clock(5.))
        self.assertIsNone(closed.invalid_reason)
        self.assertEqual(rev,2)
        with self.assertRaisesRegex(ValueError,"budget_review_not_current"):
            await reserve_reviewed_budget(identity,rev,proposal("two","step:2",10.),**args)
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
        await reserve_reviewed_budget(identity,0,proposal(phase="step:0"),**args)
        with self.assertRaises(ValueError):
            await reserve_reviewed_budget(identity,1,proposal("two","step:2",10.),**args)
        rev,closed=await record_budget_off(identity,1,operation_id="one",
            receipt=OutputCommandReceipt("off-1",False,"APPLIED",0,3.,2,"raw"),
            native_report=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok","connection_generation":2,
                    "subscription_timestamp_monotonic":4.,"device_id":0,"key":10}),
            request_started_monotonic=2.,observed_monotonic=5.,origin_monotonic=0.,elapsed=clock(5.))
        self.assertIsNone(closed.invalid_reason)
        with self.assertRaisesRegex(ValueError,"budget_step_sequence_mismatch"):
            await reserve_reviewed_budget(identity,rev,proposal("new-id","step:0",10.),**args)
        rev,pending=await reserve_reviewed_budget(identity,rev,proposal("two","step:2",10.),**args)
        self.assertEqual(rev,3)
        self.assertEqual(pending.pending.phase_id,"step:2")
        self.assertGreaterEqual(pending.reserved_program_s,60.)
