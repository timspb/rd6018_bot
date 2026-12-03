"""D34.7 original reviewed DESULF Step budget in ONE non-energizing START.

Real original SQLite review/ledger/RecipeSession/D18 state machines and the
original virtual ExecutionPort are used. Containment clocks are SYNTHETIC;
their presence in a test does not qualify any actual RD6018 hardware.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from dataclasses import replace

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from pb_domain import ChargeIntent,BatteryIdentity,BatteryChemistry
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment,ServiceReviewEvidence,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    ScopeLimits,PhaseLimits,ElapsedBounds,
)
from application.recovery_budget_runner import (
    ReviewedRecipeBudget,StepContainmentBounds,ObservedOff,
)
from application.research_desulf_existing_owner import (
    OriginalDesulfBudgetSource,OriginalDesulfBudgetBootstrap,
)
from runtime.output.command_receipt import OutputCommandReceipt
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from application.recovery_budget_store import read_budget
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_single_start_virtual_owner as base


def source_recipe():
    return {
        "id":"nir_budgeted_desulf","version":1,
        "steps":[
            {"action":"set","params":{"voltage_v":16.3,"current_a":0.5},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":1}},
        ],
    }


def composite(version=1):
    return {
        "id":"nir_budgeted_desulf_composite",
        "version":version,"battery_id":"efb-70",
        "purpose":"research",
        "limits":{"max_total_s":500,"max_transitions":10},
        "stages":[
            {"id":"diagnose","operation":"diagnostics",
             "limits":{"max_s":30}},
            {"id":"reviewed_desulf","operation":"desulf",
             "method_reference":"independent:reviewed-desulfation-method",
             "method_profile":{
                 "kind":"step",
                 "document":{"name":"nir_budgeted_desulf","version":1}},
             "limits":{"max_s":95,"max_sample_gap_s":10.,
                       "voltage_v":16.5,"current_a":1.,
                       "temperature_c":44.}},
            {"id":"rest","operation":"rest","working_s":3.,
             "limits":{"max_s":30}},
            {"id":"disposition","operation":"disposition",
             "limits":{"max_s":20}},
        ],
    }


class OriginalDesulfOneStart(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalStartCompositionAcceptance.asyncSetUp(self)
        self._patches[1].stop()   # real SQLite review, not generic fake review
        await database.close_db()
        self.original_db=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"desulf.db")
        await init_battery_registry()
        self.battery=BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Virtual Maker","EFB-70")
        await upsert_battery(self.battery,updated_at=900.)
        self.step_library=self.app._user_recipe_catalog.library
        # The generic D34 Step fixture defaults to 15.5 V, whereas the
        # actual bot's authoring catalog already uses MAX_MANUAL_VOLTAGE=17.5.
        # This virtual RECOVERY method is admitted by the original EFB
        # recipe envelope (16.5 V), not by changing the production ceiling.
        from config import MAX_MANUAL_VOLTAGE
        self.step_library.max_voltage_v=float(MAX_MANUAL_VOLTAGE)
        self.step_library.save(source_recipe())
        self.recipe=self.step_library.load("nir_budgeted_desulf",1)
        self.domain=DesulfationResearchDomain(
            "independent:research-domain",16.5,1.,90.,.1,1.5)
        limits=ScopeLimits(self.domain,150.,2)
        self.plan=ReviewedBudgetPlan(
            self.recipe.digest,limits,
            (PhaseLimits("step:0",limits),),
            ("step:0",),"independent:budget-method-review")
        self.review_evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.INSUFFICIENT,
            history_kind="confirmed_loss",
            dangerous_defect=False,
            function_reference="independent:capacity-record",
            history_reference="independent:case-history",
            method_reference="independent:reviewed-desulfation-method",
            domain_reference=self.domain.evidence_reference,
            defect_reference="independent:physical-inspection",
            desulfation_domain=self.domain,
            reviewed_budget=self.plan)
        self.review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=950.,evidence=self.review_evidence)
        self.research.save(composite(1))
        self.research.save(composite(2))
        self.pending.research_program_id="nir_budgeted_desulf_composite"
        self.pending.research_program_version=1
        self.pending.intent=ChargeIntent.RECOVERY
        self.clock=0.
        self.off_count=0
        self.issued_bounds=0
        self.app._research_desulf_budget_source=OriginalDesulfBudgetSource(
            self.app.execution_port,self.prepare_original_budget)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.original_db

    def _elapsed(self,value=None):
        x=self.clock if value is None else float(value)
        return ElapsedBounds("virtual-budget-epoch",x,x,
                             "virtual:monotonic-origin")

    def _bounds_for(self,pending):
        self.issued_bounds+=1
        return StepContainmentBounds(
            self._elapsed(),12.,16.5,1.,
            "virtual:independent-through-off-upper")

    def _monitor(self):
        return self._elapsed(),.5

    def _observed_off(self,receipt):
        self.off_count+=1
        when=self.clock
        native=(0,{
            "source":"esp_native_api",
            "source_key":"output_state_code_v2",
            "native_type":"SensorState",
            "status":"ok",
            "connection_generation":2,
            "subscription_timestamp_monotonic":when+.01,
            "device_id":0,"key":10,
        })
        physical=OutputCommandReceipt(
            "virtual-budget-physical-off-"+str(self.off_count),
            False,"APPLIED",0,when,2,"virtual-native-r18-off")
        return ObservedOff(
            physical,native,when-.2,when+.1,0.,self._elapsed(when+.1))

    def prepare_original_budget(self,**kwargs):
        identity=kwargs["identity"]
        source=kwargs["initial_native"]["source_reference"]
        ctx=ReviewedRecipeBudget(
            identity,kwargs["session_review"],
            bounds_for=self._bounds_for,
            observed_off_for=self._observed_off,
            monitor_bounds=self._monitor)
        return OriginalDesulfBudgetBootstrap(
            ctx,self._elapsed(0.),source)

    async def tick(self,t,*,output=False,current=0.,mode=0):
        self.clock=t-100.
        return await base.OriginalStartCompositionAcceptance.tick(
            self,t,output=output,current=current,mode=mode)

    async def start_accepted(self,version=1):
        self.pending.research_program_version=version
        message=FakeMessage()
        result=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(result.started,(result,message.answers))
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertEqual(self.app.execution_port.physical,[])
        advanced=await self.tick(100.,output=False)
        self.assertIn("reviewed_desulf",advanced.get("log_event",""))
        return host

    async def test_source_published_exact_recovery_step_and_review(self):
        method=self.research.load("nir_budgeted_desulf_composite",1)
        self.assertEqual(
            method["bindings"]["reviewed_desulf"]["digest"],
            self.recipe.digest)
        self.assertEqual(
            method["bindings"]["reviewed_desulf"]["method_reference"],
            self.review_evidence.method_reference)

    async def test_one_start_original_budget_RESERVE_SET_OFF_SETTLE_RETIRE_REST(self):
        for version in (1,2):
            with self.subTest(version=version):
                host=await self.start_accepted(version)
                first=await self.tick(101.,output=False)
                self.assertEqual(first,{})
                self.assertEqual(
                    self.app.execution_port.physical,[("enable",16.3)])
                original=host._research_stage_binding
                self.assertIsNotNone(original.reviewed_budget)
                identity=original.reviewed_budget.identity
                revision,ledger=await read_budget(identity)
                self.assertEqual(revision,1)
                self.assertEqual(len(ledger.entries),1)
                self.assertIsNotNone(ledger.pending)
                self.assertIsNone(ledger.retirement)
                self.assertGreater(self.issued_bounds,0)
                # The ORIGINAL Step runner, not D34, reaches its configured
                # physical OFF and the existing owner settles the budget.
                result=await self.tick(104.,output=True,current=.5)
                self.assertEqual(result,{})
                self.assertEqual(
                    [x[0] for x in self.app.execution_port.physical],
                    ["enable","off"])
                revision,ledger=await read_budget(identity)
                self.assertEqual(revision,2)
                self.assertIsNone(ledger.pending)
                self.assertIsNone(ledger.retirement)
                self.assertTrue(ledger.entries[0].settlement.verified_off)
                # The ORIGINAL Step runner has a terminal final OFF after
                # its explicit OFF step's own bounded observation window.
                terminal=await self.tick(105.,output=False)
                self.assertEqual(terminal,{})
                revision,ledger=await read_budget(identity)
                self.assertEqual(revision,3)
                self.assertIsNotNone(ledger.retirement)
                self.assertEqual(ledger.retirement.reason,
                                 "recipe_completed_verified_terminal_off")
                self.assertEqual(self.off_count,1)
                # Original Step uses two independent OFF commands: one
                # settles the phase budget; the other is its terminal OFF.
                # Only the phase settlement consumes a budget observation.
                # D18 does not advance merely from command ACK/ledger;
                # a separate fresh Native OFF must still be observed.
                moved=await self.tick(106.,output=False)
                self.assertIn("reviewed_desulf -> rest",moved.get("log_event",""))
                self.assertEqual(host._research_sequence_cursor.position,2)
                self.assertFalse(self.app.hass.live["switch"]=="on")
                await self.tick(107.,output=False)
                await self.tick(111.,output=False)
                final=await self.tick(113.,output=False)
                self.assertIn("RESEARCH_PROGRAM_FINISHED",
                              final.get("log_event",""))
                self.assertEqual(
                    [x[0] for x in self.app.execution_port.physical],
                    ["enable","off","off"])
                recorded=inspect_existing_research_session(
                    path=self.session_file,kind="composite",
                    session_id=host._research_session_id,
                    program=self.research.load(
                        "nir_budgeted_desulf_composite",version))
                self.assertEqual(recorded["status"],"RECIPE_SEQUENCE_FINISHED")
                event=next(e for e in recorded["events"]
                           if e["stage"]=="reviewed_desulf")
                self.assertEqual(event["outcome"],"COMPLETED")
                self.assertEqual(
                    event["observed"]["model_desulf"]["completed_phases"],
                    ["step:0"])
                self.assertFalse(event["observed"]["model_desulf"][
                    "chemical_effect_qualified"])
                self.assertFalse(recorded["chemical_goal_qualified"])
                host._research_sequence_cursor=None
                host.stop(clear_session=False)
                self.session_file.unlink(missing_ok=True)
                self.app.execution_port.physical.clear()
                self.issued_bounds=0
                self.off_count=0
                # A second experimental session needs a NEW independent
                # review revision; the original budget journal correctly
                # prohibits reusing one review ID as a new dose allowance.
                if version==1:
                    self.review_id=await record_service_review(
                        "efb-70",intent=ChargeIntent.RECOVERY,
                        recipe_scope="step:nir_budgeted_desulf:1",
                        reviewed_at=975.,evidence=self.review_evidence)

    async def test_first_set_rejects_conflicting_output_state(self):
        host=await self.start_accepted()
        # The original physical port has not enabled anything. A fresh
        # Native R18=ON conflicting with the initial D34 OFF requirement
        # must not reserve budget or dispatch a first SET.
        fault=await self.tick(101.,output=True,current=.2)
        self.assertIn("RESEARCH_STOP",fault["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),0)
        self.assertIsNone(host._research_desulf_completed)

    async def test_terminal_r18_still_on_cannot_complete_treatment(self):
        host=await self.start_accepted()
        await self.tick(101.,output=False)
        await self.tick(104.,output=True,current=.5)
        await self.tick(105.,output=False)
        self.assertIsNotNone((
            await read_budget(
                host._research_stage_binding.reviewed_budget.identity))[1]
                .retirement)
        # A previous OFF action and budget retirement are not equivalent to
        # a new Native R18 OFF cohort: reject and never grant another ON.
        fault=await self.tick(106.,output=True,current=.1)
        self.assertIn("RESEARCH_STOP",fault["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(host._research_sequence_cursor.position,1)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)
        await self.tick(107.,output=False)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)

    async def test_original_budget_halt_blocks_terminal_success(self):
        from application.recovery_budget_store import halt_budget
        from runtime.charge.strategy.recovery_budget_ledger import BudgetHalt
        host=await self.start_accepted()
        await self.tick(101.,output=False)
        identity=host._research_stage_binding.reviewed_budget.identity
        await self.tick(104.,output=True,current=.5)
        revision,_=await read_budget(identity)
        await halt_budget(identity,revision,BudgetHalt("virtual:stop-before-retire"))
        fault=await self.tick(105.,output=False)
        self.assertIn("RESEARCH_STOP",fault["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertIsNone(host._research_desulf_completed)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)

    async def test_standalone_numeric_review_remains_on_hold(self):
        from application.start_service_review import review_automatic_start
        result=await review_automatic_start(
            profile="EFB",capacity_ah=70.,battery_id="efb-70",
            intent=ChargeIntent.RECOVERY,condition=self.pending.condition,
            scope="step:nir_budgeted_desulf:1")
        self.assertFalse(result.allowed)
        self.assertEqual(result.detail,"numeric_domain_budget_not_executable")

    async def test_missing_original_physical_source_refuses_before_first_ON(self):
        self.app._research_desulf_budget_source=None
        outcome=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(outcome.started)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_superseded_review_does_not_authorize_first_SET(self):
        host=await self.start_accepted()
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=self.review_evidence)
        result=await self.tick(101.,output=False)
        self.assertIn("RESEARCH_STOP",result["log_event"])
        self.assertEqual(self.app.execution_port.physical[0][0],
                         "containment_off")
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),0)

    async def test_missing_physical_clock_never_reserves_or_enables(self):
        original=self.app._research_desulf_budget_source
        def incomplete(**kwargs):
            result=self.prepare_original_budget(**kwargs)
            return replace(result,budget=replace(
                result.budget,monitor_bounds=None))
        self.app._research_desulf_budget_source=OriginalDesulfBudgetSource(
            original.port,incomplete)
        host=await self.start_accepted()
        fault=await self.tick(101.,output=False)
        self.assertIn("RESEARCH_STOP",fault["log_event"])
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),0)

if __name__=="__main__":
    import unittest
    unittest.main()
