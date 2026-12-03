from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
import time

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment)
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import ScopeLimits,PhaseLimits
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from application.research_desulf_existing_owner import OriginalDesulfBudgetSource
from application.start_transaction_service import start_profile_transactional_result
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish)
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from battery_registry import record_service_review
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_single_start_manufacturer_finish as finish_base
from tests import test_d34_one_start_original_desulf_budget as desulf


def model_recovery_model():
    doc=finish_base.composed_finish(1)
    doc["id"]="nir_model_recovery_model"
    doc["limits"]["max_total_s"]=14000.
    doc["limits"]["max_transitions"]=25
    original=doc["stages"]
    native=deepcopy(original[1])
    native["id"]="post_desulf_main"
    finish=deepcopy(original[2])
    finish["id"]="post_desulf_finish"
    reviewed=deepcopy(desulf.composite()["stages"][1])
    original[3:3]=[reviewed,native,finish]
    return doc


class ManufacturerFinishDesulfManufacturerFinish(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncSetUp(self)
        self._patches[1].stop()
        from config import MAX_MANUAL_VOLTAGE
        library=self.app._user_recipe_catalog.library
        library.max_voltage_v=float(MAX_MANUAL_VOLTAGE)
        library.save(desulf.source_recipe())
        self.recipe=library.load("nir_budgeted_desulf",1)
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
            reviewed_at=975.,evidence=self.review_evidence)
        self.research.save(model_recovery_model())
        self.pending.research_program_id="nir_model_recovery_model"
        self.pending.research_program_version=1
        self.pending.intent=ChargeIntent.NORMAL
        self.wall_base=time.time()
        self.clock=0.
        self.off_count=0
        self.issued_bounds=0
        self.app._research_desulf_budget_source=OriginalDesulfBudgetSource(
            self.app.execution_port,self.prepare_original_budget)

    async def asyncTearDown(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncTearDown(self)

    def prepare_original_budget(self,**kwargs):
        return desulf.OriginalDesulfOneStart.prepare_original_budget(
            self,**kwargs)
    def _elapsed(self,value=None):
        return desulf.OriginalDesulfOneStart._elapsed(self,value)
    def _bounds_for(self,pending):
        return desulf.OriginalDesulfOneStart._bounds_for(self,pending)
    def _monitor(self):
        return desulf.OriginalDesulfOneStart._monitor(self)
    def _observed_off(self,receipt):
        return desulf.OriginalDesulfOneStart._observed_off(self,receipt)

    async def finish_tick(self,t,*,output=False,current=0.):
        # Original budget source is method-local, not programme-long.
        # Manufacturer MAIN+FINISH consumed the preceding 330s; the DESULF
        # physical budget starts at its own independent method epoch.
        self.clock=max(0.,t-430.)
        return await finish_base.ResearchSingleStartManufacturerFinish.finish_tick(
            self,t,output=output,current=current)

    async def to_physical_desulf(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertEqual(len(host._research_method_reviews),3)
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+105.,
            voltage=14.,current=.2,ah=.1))
        first_off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=first_off.native_off_witness_reference,
            observed_at_s=self.wall_base+106.)
        await self.finish_tick(110.,output=False)
        for t in (120.,180.,240.,300.,360.,420.):
            outcome=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        actual=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return actual(controller,witness=witness,
                          observed_at_s=observed_at_s,
                          session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(422.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        main=await self.finish_tick(425.,output=False)
        self.assertIn("native_main -> reviewed_finish",main.get("log_event",""))
        finish=await self.finish_tick(430.,output=False)
        self.assertIn("reviewed_finish -> reviewed_desulf",finish.get("log_event",""))
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertNotIn("step_recipe_selection_v1",raw)
        return host

    async def test_real_model_finish_desulf_model_finish_same_original_start(self):
        host=await self.to_physical_desulf()
        active=await self.finish_tick(435.,output=False)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertEqual(self.app.execution_port.physical[-1][0],"enable")
        settled=await self.finish_tick(439.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",settled.get("log_event",""))
        settled=await self.finish_tick(440.,output=False)
        self.assertNotIn("RESEARCH_STOP",settled.get("log_event",""))
        bridge=await self.finish_tick(441.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_main",
                      bridge.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        normal=await self.finish_tick(442.,output=False)
        self.assertNotIn("RESEARCH_STOP",normal.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        sid=host._v2_trace_session_id
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),4)

        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+450.,
            voltage=14.,current=.2,ah=.15))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+451.)
        pending=await self.finish_tick(455.,output=False)
        self.assertNotIn("RESEARCH_STOP",pending.get("log_event",""))
        for t in (465.,525.,585.,645.,705.,765.):
            ongoing=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(767.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "post_desulf_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        step=await self.finish_tick(770.,output=False)
        self.assertIn("post_desulf_main -> post_desulf_finish",
                      step.get("log_event",""))
        step=await self.finish_tick(775.,output=False)
        self.assertIn("post_desulf_finish -> rest",
                      step.get("log_event",""))
        for t in (780.,785.,790.,810.,815.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if outcome.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertIn("RESEARCH_PROGRAM_FINISHED",outcome.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([event["stage"] for event in history],[
            "diagnose","native_main","reviewed_finish","reviewed_desulf",
            "post_desulf_main","post_desulf_finish","rest","disposition"])
        decision=history[-1]["observed"]["service_disposition"]
        self.assertEqual(decision["original_verified_treatment_visits"],1)
        self.assertFalse(decision["chemical_restoration_proven"])
        self.assertFalse(decision["may_start_next_charge"])
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],sid)
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]),3)


if __name__=="__main__":
    import unittest
    unittest.main()
