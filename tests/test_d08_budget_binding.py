"""Existing service review and typed OFF receipt contracts, no physical I/O."""
from dataclasses import replace
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from application.recovery_budget_binding import check_budget_binding
from application.recovery_budget_off_evidence import settlement_from_off_receipt, record_budget_off
from runtime.charge.evidence.service_assessment import (
    SessionServiceReview, ServiceReviewEvidence, FunctionalAssessment,
)
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.output.command_receipt import OutputCommandReceipt
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.strategy.recovery_budget_ledger import (
    PhaseLimits,
    reserve_exposure, settle_exposure,
)
from pb_domain import BatteryIdentity, BatteryChemistry, BatteryCondition, ChargeIntent
from tests.test_d08_recovery_budget_ledger import fixture, clock, proposal


class OffReceiptTests(unittest.TestCase):
    def test_receipt_and_post_native_callback_both_required(self):
        receipt=OutputCommandReceipt("off-1",False,"APPLIED",0,5,2,"raw")
        native=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
            "native_type":"SensorState","status":"ok","connection_generation":2,
            "subscription_timestamp_monotonic":6.,"device_id":0,"key":10})
        def convert(**changes):
            args=dict(operation_id="one",receipt=receipt,native_report=native,
                request_started_monotonic=4.,observed_monotonic=7.,origin_monotonic=0.,elapsed=clock(7.))
            args.update(changes)
            return settlement_from_off_receipt(**args)
        ledger=reserve_exposure(fixture(),proposal())
        result=convert()
        self.assertTrue(result.verified_off)
        self.assertEqual(settle_exposure(ledger,result).invalid_reason,None)
        for changes in (
            dict(receipt=True),dict(receipt=replace(receipt,requested_target=True)),
            dict(receipt=replace(receipt,terminal_status="TIMEOUT")),
            dict(native_report=(0,{**native[1],"connection_generation":3})),
            dict(native_report=(0,{**native[1],"subscription_timestamp_monotonic":5.})),
            dict(native_report=(0,{**native[1],"source":"ha"})),
            dict(native_report=(1,native[1])),dict(native_report=None),
            dict(observed_monotonic=100.),dict(request_started_monotonic=5.5),
            dict(elapsed=None),dict(elapsed=clock(1.)),dict(origin_monotonic=9.)):
            with self.subTest(changes=changes):
                r=convert(**changes)
                self.assertFalse(r.verified_off)
                self.assertIsNone(r.at)
                self.assertIsNotNone(settle_exposure(ledger,r).invalid_reason)


    def test_receipt_reuse_cannot_be_hidden_by_new_callback_timestamp(self):
        receipt=OutputCommandReceipt("same-off",False,"APPLIED",0,5,2,"raw")
        native=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
            "native_type":"SensorState","status":"ok","connection_generation":2,
            "subscription_timestamp_monotonic":6.,"device_id":0,"key":10})
        first=settlement_from_off_receipt(operation_id="one",receipt=receipt,native_report=native,
                request_started_monotonic=4.,observed_monotonic=7.,origin_monotonic=0.,elapsed=clock(7.))
        ledger=settle_exposure(reserve_exposure(fixture(),proposal()),first)
        ledger=reserve_exposure(ledger,proposal("two","main",10.))
        # Even if a caller reuses the receipt with a different post-OFF
        # observation, the original immutable receipt identity is consumed.
        second=settlement_from_off_receipt(operation_id="two",receipt=receipt,
            native_report=(0,{**native[1],"subscription_timestamp_monotonic":12.}),
            request_started_monotonic=4.,observed_monotonic=13.,origin_monotonic=0.,elapsed=clock(13.))
        self.assertTrue(second.verified_off)
        self.assertNotEqual(first.evidence_reference,second.evidence_reference)
        self.assertEqual(settle_exposure(ledger,second).invalid_reason,"off_evidence_replayed")


    def test_off_request_must_follow_reservation_even_if_receipt_is_unique(self):
        ledger=reserve_exposure(fixture(),proposal(t=10.))
        receipt=OutputCommandReceipt("other-off",False,"APPLIED",0,11.,2,"raw")
        native=(0,{"source":"esp_native_api","source_key":"output_state_code_v2",
            "native_type":"SensorState","status":"ok","connection_generation":2,
            "subscription_timestamp_monotonic":12.,"device_id":0,"key":10})
        result=settlement_from_off_receipt(operation_id="one",receipt=receipt,native_report=native,
            request_started_monotonic=9.,observed_monotonic=13.,origin_monotonic=0.,elapsed=clock(13.))
        self.assertTrue(result.verified_off)
        self.assertEqual(settle_exposure(ledger,result).invalid_reason,"off_request_predates_reservation")
        reviewed=reserve_exposure(replace(fixture(),reviewed=True),proposal())
        from tests.test_d08_recovery_budget_ledger import off
        self.assertEqual(settle_exposure(reviewed,off("one",5.)).invalid_reason,"typed_off_evidence_missing")


class BindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_current_review_and_recipe_content_are_checked_without_authorization(self):
        recipe=parse_recipe({"id":"fixture","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.5,"current_a":1.},
             "until":{"after_seconds":10}},
            {"action":"off","params":{},"until":{"after_seconds":1}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        plan=fixture().plan
        plan=replace(plan,identity=replace(plan.identity,recipe_scope="step:fixture:1",
                                           recipe_digest=recipe.digest),
                     phases=(PhaseLimits("step:0",plan.phases[0].limits),))
        identity=plan.identity
        binding=SessionServiceReview(identity.review_id,identity.session_id,identity.battery_id,
                                     "recovery",identity.recipe_scope)
        reviewed=ReviewedBudgetPlan(recipe.digest,plan.program,plan.phases,("step:0",),"synthetic complete plan review")
        evidence=ServiceReviewEvidence(FunctionalAssessment.INSUFFICIENT,"confirmed_loss",False,
                  "load","history","method","synthetic method","inspection",plan.phases[0].limits.domain,reviewed)
        record=SimpleNamespace(current=True,review_id=identity.review_id,recipe_scope=identity.recipe_scope,
                    intent=ChargeIntent.RECOVERY,condition=BatteryCondition.UNKNOWN,
                    identity=BatteryIdentity(identity.battery_id,BatteryChemistry.EFB,100.,"test","model"),
                    evidence=evidence)
        async def check(**changes):
            args=dict(plan=plan,session_review=binding,selected_recipe=recipe,selected_native=None)
            args.update(changes)
            return await check_budget_binding(**args)
        with patch("application.recovery_budget_binding.latest_service_review",new_callable=AsyncMock,
                   return_value=record):
            result=await check()
            self.assertTrue(result.valid,result.reason)
            self.assertIn("identity_match_only",result.reason)
            changed=replace(plan,program=replace(plan.program,max_wall_s=plan.program.max_wall_s+1))
            self.assertFalse((await check(plan=changed)).valid)
            record.evidence=replace(evidence,reviewed_budget=None)
            self.assertEqual((await check()).reason,"complete_reviewed_budget_missing")
            record.evidence=evidence
            # A reviewed plan with an extraneous or missing active step must
            # not be admitted merely because its stored limits match.
            extra=replace(plan,phases=plan.phases+(PhaseLimits("step:1",plan.phases[0].limits),))
            record.evidence=replace(evidence,reviewed_budget=replace(reviewed,phases=extra.phases))
            self.assertEqual((await check(plan=extra)).reason,"budget_active_step_coverage_mismatch")
            record.evidence=evidence
            self.assertFalse((await check(session_review=replace(binding,review_id=2))).valid)
            self.assertFalse((await check(selected_recipe=replace(recipe,digest="bad"))).valid)
            self.assertFalse((await check(selected_recipe=None)).valid)
            record.current=False
            self.assertFalse((await check()).valid)
            record.current=True
            record.evidence=replace(evidence,dangerous_defect=True)
            self.assertFalse((await check()).valid)

class SettlementStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_typed_native_settlement_persists_unknown_and_revision(self):
        import tempfile
        from pathlib import Path
        import database
        from application.recovery_budget_store import create_budget, reserve_budget, read_budget
        with tempfile.TemporaryDirectory() as root, patch.object(database,"DB_PATH",str(Path(root)/"test.db")):
            ledger=fixture(); identity=ledger.plan.identity
            await create_budget(ledger)
            await reserve_budget(identity,0,proposal())
            rev,state=await record_budget_off(identity,1,operation_id="one",
                receipt=None,native_report=None,request_started_monotonic=4.,
                observed_monotonic=7.,origin_monotonic=0.,elapsed=clock(7.))
            self.assertEqual(rev,2)
            self.assertIsNone(state.reserved_program_s)
            self.assertEqual(await read_budget(identity),(rev,state))
            with self.assertRaises(ValueError):
                await record_budget_off(identity,1,operation_id="one",
                    receipt=None,native_report=None,request_started_monotonic=4.,
                    observed_monotonic=7.,origin_monotonic=0.,elapsed=clock(7.))
