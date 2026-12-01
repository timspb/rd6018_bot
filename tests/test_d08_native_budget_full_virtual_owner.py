"""Reviewed recovery step budget: real source-to-stage-to-SQLite full lifecycle.

Synthetic clock/physical bounds and fake output are NEVER a real hardware
qualification; this exercises the existing production step owner and existing
durable runner, journal + reviewed battery SQLite BEGIN/RESERVE/SETTLE/RETIRE.
"""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import database
from battery_registry import init_battery_registry, upsert_battery, record_service_review
from pb_domain import BatteryIdentity, BatteryChemistry, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence, SessionServiceReview,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,BudgetLedger,ElapsedBounds,ScopeLimits,PhaseLimits,
)
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.programs.recipe_runner_store import load_runner
from runtime.charge.programs.recipe_journal import read_events
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_session_lifecycle import RecipeSession
from application.execution_intent.models import SafetyContext
from application.charge_session_tick import run_charge_session_tick
from application.recovery_budget_store import (
    create_reviewed_budget,read_budget,
)
from application.recovery_budget_runner import (
    ReviewedRecipeBudget,StepContainmentBounds,ObservedOff,
)
from runtime.output.command_receipt import OutputCommandReceipt
from tests.test_user_recipe_full_cycle import FakePort


class FullNativeBudgetVirtualOwnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old_db=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"budget.db")
        await init_battery_registry()
        self.battery=BatteryIdentity(
            "synthetic:budget",BatteryChemistry.EFB,72.,"Synthetic","EFB-72")
        await upsert_battery(self.battery,updated_at=100.)
        self.recipe=parse_recipe({"id":"reviewed_budget_loop","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.2,"current_a":.5},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":1}},
            {"action":"wait","params":{},"until":{"after_seconds":2}},
            {"action":"set","params":{"voltage_v":14.2,"current_a":.5},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":1}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        domain=DesulfationResearchDomain(
            "synthetic:method",15.,1.,90.,.1,1.5)
        limits=ScopeLimits(domain,150.,3)
        program=ScopeLimits(domain,200.,5)
        reviewed=ReviewedBudgetPlan(
            self.recipe.digest,program,(
                PhaseLimits("step:0",limits),PhaseLimits("step:3",limits)),
            ("step:0","step:3"),"synthetic:reviewed-source")
        self.review_id=await record_service_review(
            self.battery.battery_id,intent=ChargeIntent.RECOVERY,
            recipe_scope="step:reviewed_budget_loop:1",reviewed_at=120.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",dangerous_defect=False,
                function_reference="synthetic:capacity",
                history_reference="synthetic:history",
                method_reference="synthetic:method",
                domain_reference=domain.evidence_reference,
                defect_reference="synthetic:inspection",
                desulfation_domain=domain,reviewed_budget=reviewed))
        self.identity=BudgetIdentity(
            "budget-session",self.battery.battery_id,self.review_id,
            "step:reviewed_budget_loop:1",self.recipe.digest)
        self.binding_review=SessionServiceReview(
            self.review_id,"budget-session",self.battery.battery_id,
            "recovery","step:reviewed_budget_loop:1")
        self.initial=BudgetLedger(reviewed.bind(self.identity),
            ElapsedBounds("synthetic-epoch",0.,0.,"synthetic:initial"),
            "synthetic:initial-physical-OFF")
        await create_reviewed_budget(
            self.initial,session_review=self.binding_review,
            selected_recipe=self.recipe,selected_native=None)
        self.port=FakePort()
        self.port.output=False
        self.stop=Mock()
        self.origin_time=100.
        self.clock=1.
        self.off_count=0
        self.state_path=Path(self.temp.name)/"runner.json"
        self.journal_path=Path(self.temp.name)/"events.jsonl"
        self.context=ReviewedRecipeBudget(
            self.identity,self.binding_review,
            bounds_for=self.bounds_for,
            observed_off_for=self.observed_off_for,
            monitor_bounds=self.monitor_bounds)
        session=RecipeSession(
            self.recipe,RecipeExecutionIdentity("budget-session","trace"))
        self.stage_binding=ExistingRecipeBinding(
            session,self.port,SafetyContext(),15.5,self.state_path,
            journal_path=self.journal_path,reviewed_budget=self.context)
        self.host=SimpleNamespace(
            current_stage="Main Charge",is_active=True,
            _existing_recipe_execution_binding=self.stage_binding,
            _cap_current=lambda value:value,stop=self.stop)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old_db

    def elapsed(self,when=None):
        value=self.clock if when is None else when
        return ElapsedBounds("synthetic-epoch",value,value,
                             "synthetic:bounded-clock")

    def bounds_for(self,pending):
        return StepContainmentBounds(
            self.elapsed(),12.,15.,1.,"synthetic:worst-case-r18-off")

    def monitor_bounds(self):
        return self.elapsed(self.clock+.1),.5

    def observed_off_for(self,receipt):
        self.off_count+=1
        completed=6. if self.off_count==1 else 15.
        req=completed-1.
        off_receipt=OutputCommandReceipt(
            "synthetic-off-"+str(self.off_count),False,"APPLIED",0,
            completed,2,"synthetic-output-receipt")
        native=(0,{
            "source":"esp_native_api","source_key":"output_state_code_v2",
            "native_type":"SensorState","status":"ok",
            "connection_generation":2,"subscription_timestamp_monotonic":completed+.1,
            "device_id":0,"key":10})
        return ObservedOff(
            off_receipt,native,req,completed+.2,0.,self.elapsed(completed+.2))

    def native_off(self):
        return {"switch":False,"output_state_code_v2":0,
                "_meta":{"output_state_code_v2":{
                    "source":"esp_native_api",
                    "source_key":"output_state_code_v2",
                    "native_type":"SensorState","status":"ok",
                    "connection_generation":1,
                    "subscription_timestamp_monotonic":time.monotonic(),
                }}}

    async def cycle(self,now,clock,*,native=None):
        self.clock=clock
        if native is None and not self.port.output:
            native=self.native_off()
        with patch("application.charge_session_tick.time.time",return_value=now):
            return await run_charge_session_tick(
                self.host,14.2,.2,25.,True,.1,
                output_is_on=self.port.output,native_live=native)

    async def test_complete_real_owner_two_reservations_off_settlements_retirement(self):
        actions=[]
        for now,clock in ((100.,1.),(102.,2.),(103.,7.),
                          (105.,8.),(107.,10.),(109.,11.)):
            action=await self.cycle(now,clock)
            actions.append(action)
            self.assertEqual(action,{},(now,action))
        revision,ledger=await read_budget(self.identity)
        self.assertEqual(revision,5) # BEGIN revision 0; RESERVE/SETTLE x2, RETIRE
        self.assertEqual(len(ledger.entries),2)
        self.assertIsNone(ledger.pending)
        self.assertIsNone(ledger.invalid_reason)
        self.assertIsNone(ledger.halt)
        self.assertIsNotNone(ledger.retirement)
        self.assertEqual(ledger.retirement.reason,
                         "recipe_completed_verified_terminal_off")
        self.assertEqual([x[0] for x in self.port.actions],
                         ["enable","off","enable","off","off"])
        self.assertEqual(self.off_count,2)
        self.assertTrue(load_runner(self.state_path,self.recipe).completed)
        self.assertFalse(self.port.output)
        self.stop.assert_called_once_with(clear_session=True)
        self.assertIsNone(self.host._existing_recipe_execution_binding)
        self.assertTrue(self.journal_path.exists())

    async def test_terminal_retirement_refuses_duplicate_or_reordered_spent_phases(self):
        from runtime.charge.programs.recipe_dispatch import ActionReceipt
        from unittest.mock import AsyncMock
        for now,clock in ((100.,1.),(102.,2.),(103.,7.),
                          (105.,8.),(107.,10.),(109.,11.)):
            self.assertEqual(await self.cycle(now,clock),{})
        revision,closed=await read_budget(self.identity)
        self.assertIsNotNone(closed.retirement)
        current=replace(closed,retirement=None)
        original=self.stage_binding.session
        self.assertTrue(original.state.completed)
        assert len(current.entries)==2
        first,second=current.entries
        invalid_cases={
            "duplicate_phase":replace(current,entries=(first,first)),
            "reordered_phase":replace(current,entries=(second,first)),
            "wrong_operation_id":replace(current,entries=(first,replace(
                second,reservation=replace(second.reservation,
                                           operation_id="synthetic-other")))),
            "receipt_replayed":replace(current,entries=(first,replace(
                second,settlement=replace(second.settlement,
                                          receipt_key=first.settlement.receipt_key)))),
            "witness_replayed":replace(current,entries=(first,replace(
                second,settlement=replace(second.settlement,
                    evidence_reference=first.settlement.evidence_reference)))),
        }
        for name,manipulated in invalid_cases.items():
            with self.subTest(name=name),patch(
                "application.recovery_budget_store.read_budget",
                new=AsyncMock(return_value=(4,manipulated))),patch(
                "application.recovery_budget_store.retire_budget",
                new=AsyncMock()) as writer:
                with self.assertRaisesRegex(
                        ValueError,"budget_unsettled_or_phase_coverage_incomplete"):
                    await self.context.retire_if_completed(
                        original,ActionReceipt("synthetic-terminal",True,True,True))
                writer.assert_not_awaited()

    async def test_superseded_current_review_prevents_first_reserved_on(self):
        from battery_registry import latest_service_review
        current=await latest_service_review(self.battery.battery_id)
        self.assertIsNotNone(current)
        await record_service_review(
            self.battery.battery_id,intent=ChargeIntent.RECOVERY,
            recipe_scope="step:reviewed_budget_loop:1",reviewed_at=140.,
            evidence=current.evidence)
        result=await self.cycle(100.,1.)
        self.assertTrue(result["turn_off"])
        self.assertEqual(self.port.actions,[])
        rev,ledger=await read_budget(self.identity)
        self.assertEqual(rev,0)
        self.assertEqual(ledger.entries,())
        self.assertFalse(ledger.retirement)
        self.assertIsNotNone(load_runner(self.state_path,self.recipe).pending)
        self.assertTrue((await self.cycle(102.,2.))["turn_off"])
        self.assertEqual(self.port.actions,[])

    async def test_unqualified_off_settlement_never_retires_or_allows_next_set(self):
        self.context=replace(self.context,observed_off_for=None)
        self.stage_binding.reviewed_budget=self.context
        self.assertEqual(await self.cycle(100.,1.),{})
        self.assertEqual([x[0] for x in self.port.actions],["enable"])
        fault=await self.cycle(102.,2.)
        self.assertTrue(fault["turn_off"])
        self.assertEqual([x[0] for x in self.port.actions],["enable","off"])
        revision,ledger=await read_budget(self.identity)
        self.assertEqual(revision,2)
        self.assertIsNotNone(ledger.invalid_reason)
        self.assertIsNone(ledger.retirement)
        self.assertIsNone(ledger.pending)
        self.assertTrue((await self.cycle(105.,7.))["turn_off"])
        self.assertEqual([x[0] for x in self.port.actions],["enable","off"])
        self.stop.assert_not_called()

    async def test_crash_restarts_inactive_with_spent_reservation(self):
        from application.recipe_session_lifecycle import restore_durable_recipe_session
        self.assertEqual(await self.cycle(100.,1.),{})
        rev,ledger=await read_budget(self.identity)
        self.assertEqual(rev,1)
        self.assertIsNotNone(ledger.pending)
        self.stage_binding.session=restore_durable_recipe_session(
            recipe=self.recipe,identity=self.stage_binding.session.identity,
            state_path=self.state_path)
        self.assertTrue(self.stage_binding.session.restored_inactive)
        fault=await self.cycle(102.,2.)
        self.assertTrue(fault["turn_off"])
        self.assertIn("SAFETY_STOP",fault["log_event"])
        self.assertEqual([x[0] for x in self.port.actions],["enable"])
        self.assertEqual((await read_budget(self.identity))[0],rev)
        self.assertIsNotNone((await read_budget(self.identity))[1].pending)

    async def test_missing_virtual_containment_proof_halts_without_reserve(self):
        self.context=replace(self.context,monitor_bounds=None)
        self.stage_binding.reviewed_budget=self.context
        result=await self.cycle(100.,1.)
        self.assertTrue(result["turn_off"])
        self.assertEqual(self.port.actions,[])
        revision,ledger=await read_budget(self.identity)
        self.assertIsNotNone(ledger.halt)
        self.assertEqual(len(ledger.entries),0)
        self.assertIsNone(ledger.retirement)


if __name__=="__main__":
    unittest.main()
