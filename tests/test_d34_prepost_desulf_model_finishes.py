from __future__ import annotations

"""D34.26: model-required manufacturer FINISH on EACH of four NORMAL visits.

Positive real-original virtual D18 one START:
NORMAL + manufacturer FINISH -> recorded REST -> C20 FULL ->
NORMAL + manufacturer FINISH -> budgeted original DESULF ->
NORMAL + manufacturer FINISH -> recorded REST -> C20 FULL ->
NORMAL + manufacturer FINISH -> final D11.
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence, FunctionalAssessment,
)
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import ScopeLimits,PhaseLimits
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from application.research_desulf_existing_owner import OriginalDesulfBudgetSource
from application.research_capacity_preparation import CapacityPreparationSources
from battery_registry import record_service_review
from tests import test_d34_repeated_manufacturer_finish as repeated
from tests import test_d34_one_start_original_capacity as capacity_base
from tests import test_d34_one_start_original_desulf_budget as desulf
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.discharge.cdc_interlock import ChargePath


def full_model_prepost_desulf(version=3):
    doc=repeated.complete_model_program(version)
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=55
    original=doc["stages"]
    index=next(i for i,s in enumerate(original)
               if s["id"]=="post_measurement_rest")
    second_main=deepcopy(next(s for s in original
                             if s["id"]=="post_measurement_main"))
    second_main["id"]="post_treatment_main"
    second_finish=deepcopy(next(s for s in original
                               if s["id"]=="post_measurement_finish"))
    second_finish["id"]="post_treatment_finish"
    reviewed=deepcopy(desulf.composite()["stages"][1])
    original[index:index]=[reviewed,second_main,second_finish]
    return doc


class ManufacturerFinishBeforeAfterDesulf(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await capacity_base.OriginalCapacitySingleStart.asyncSetUp(self)
        self._patches[1].stop()
        from config import MAX_MANUAL_VOLTAGE
        catalog=self.app._user_recipe_catalog.library
        catalog.max_voltage_v=float(MAX_MANUAL_VOLTAGE)
        catalog.save(desulf.source_recipe())
        recipe=catalog.load("nir_budgeted_desulf",1)
        self.domain=DesulfationResearchDomain(
            "independent:research-domain",16.5,1.,90.,.1,1.5)
        limits=ScopeLimits(self.domain,150.,2)
        self.plan=ReviewedBudgetPlan(
            recipe.digest,limits,(PhaseLimits("step:0",limits),),
            ("step:0",),"independent:budget-method-review")
        self.review_evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.INSUFFICIENT,
            history_kind="confirmed_loss",dangerous_defect=False,
            function_reference="independent:capacity-record",
            history_reference="independent:case-history",
            method_reference="independent:reviewed-desulfation-method",
            domain_reference=self.domain.evidence_reference,
            defect_reference="independent:physical-inspection",
            desulfation_domain=self.domain,reviewed_budget=self.plan)
        self.review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=self.review_evidence)
        self.clock=0.
        self.off_count=0
        self.issued_bounds=0
        self.app._research_desulf_budget_source=OriginalDesulfBudgetSource(
            self.app.execution_port,self.prepare_original_budget)
        self.research.save(full_model_prepost_desulf())
        self.pending.research_program_id="nir_model_capacity"
        self.pending.research_program_version=3
        self.app._research_capacity_sources=CapacityPreparationSources(
            None,self.review_model,self.review_isolation,
            self.comparison_review)
        self.comparison_reviews=[]

    async def asyncTearDown(self):
        await capacity_base.OriginalCapacitySingleStart.asyncTearDown(self)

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

    def comparison_review(self,*args,**kwargs):
        from tests.test_d34_comparable_capacity_cycles import ComparedCapacityCycles
        return ComparedCapacityCycles.comparison_review(self,*args,**kwargs)
    def review_model(self,*args):
        return capacity_base.OriginalCapacitySingleStart.review_model(self,*args)
    def review_isolation(self,*args):
        return capacity_base.OriginalCapacitySingleStart.review_isolation(self,*args)
    async def finish_tick(self,t,*,output=False,current=0.):
        self.clock=max(0.,t-874.)
        return await capacity_base.OriginalCapacitySingleStart.finish_tick(
            self,t,output=output,current=current)
    async def record_original_rest(self,*args,**kwargs):
        return await capacity_base.OriginalCapacitySingleStart.record_original_rest(
            self,*args,**kwargs)

    async def finish_one_native(self,host,*,native_id,finish_id,start_at):
        """Use original MAIN/OFF, D08 watchdog and original terminal receipt."""
        from types import SimpleNamespace
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+start_at+10.,
            voltage=14.,current=.2,ah=.1))
        first=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=first.native_off_witness_reference,
            observed_at_s=self.wall_base+start_at+11.)
        admission=await self.finish_tick(start_at+15.,output=False)
        self.assertNotIn("RESEARCH_STOP",admission.get("log_event",""))
        for delta in (25.,85.,145.,205.,265.,325.):
            outcome=await self.finish_tick(
                start_at+delta,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(
                controller,witness=witness,observed_at_s=observed_at_s,
                session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(start_at+327.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertFalse(host._model_finish_watchdog_armed)
        advanced=await self.finish_tick(start_at+330.,output=False)
        self.assertIn(native_id+" -> "+finish_id,
                      advanced.get("log_event",""))
        returned=await self.finish_tick(start_at+335.,output=False)
        self.assertNotIn("RESEARCH_STOP",returned.get("log_event",""))
        return returned

    async def run_first_capacity(self):
        host=await capacity_base.OriginalCapacitySingleStart.prepare_original_capacity(
            self)
        for t in (505.,510.,515.,520.,525.,530.):
            result=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "post_measurement_main"):
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertIs(self.paired.path,ChargePath.OPEN)
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "post_measurement_main")
        return host

    async def run_first_recharge_and_original_desulf(self):
        host=await self.run_first_capacity()
        sid=host._v2_trace_session_id
        closing=await self.finish_tick(535.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",closing.get("log_event",""))
        charge=await self.finish_tick(540.,output=False)
        self.assertNotIn("RESEARCH_STOP",charge.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")
        outcome=await self.finish_one_native(
            host,native_id="post_measurement_main",
            finish_id="post_measurement_finish",start_at=540.)
        self.assertIn("post_measurement_finish -> reviewed_desulf",
                      outcome.get("log_event",""))
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])
        step=await self.finish_tick(880.,output=False)
        self.assertNotIn("RESEARCH_STOP",step.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        started=await self.finish_tick(884.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",started.get("log_event",""))
        stopped=await self.finish_tick(885.,output=False)
        self.assertNotIn("RESEARCH_STOP",stopped.get("log_event",""))
        retired=await self.finish_tick(886.,output=False)
        self.assertIn("reviewed_desulf -> post_treatment_main",
                      retired.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_trace_session_id,sid)
        treatment=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(treatment["stage"],"reviewed_desulf")
        self.assertTrue(treatment["observed"]["model_desulf"][
            "budget_retirement_reference"])
        self.assertFalse(treatment["observed"]["model_desulf"][
            "chemical_effect_qualified"])
        return host

    async def run_four_models_and_two_full_C20(self):
        import database,aiosqlite
        from runtime.charge.observability.voltage_relaxation import (
            VoltageRelaxationRecorder,
        )
        from tests.test_voltage_relaxation import (
            context,sample as rest_sample,
        )
        host=await self.run_first_recharge_and_original_desulf()
        sid=host._v2_trace_session_id
        third=await self.finish_tick(887.,output=False)
        self.assertNotIn("RESEARCH_STOP",third.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_treatment_main")
        outcome=await self.finish_one_native(
            host,native_id="post_treatment_main",
            finish_id="post_treatment_finish",start_at=887.)
        self.assertIn("post_treatment_finish -> post_measurement_rest",
                      outcome.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear"]*3)
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertEqual(charge.charge_session_reference,sid)
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in (1227.,1257.,1287.):
                pending=await self.finish_tick(stamp,output=False)
                self.assertNotIn("RESEARCH_STOP",pending.get("log_event",""))
                source=context(
                    live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,
                    next_stage="DONE")
                source["safe_wait_stage"]="Done"
                source["battery_id"]="efb-70"
                await recorder.observe(db,**source)
        advanced=await self.finish_tick(1292.,output=False)
        self.assertIn("post_measurement_rest -> post_measurement_load",
                      advanced.get("log_event",""))
        for t in (1297.,1302.,1307.,1312.,1317.,1322.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "final_main"):
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "final_main")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "post_measurement_main","post_measurement_finish",
            "reviewed_desulf","post_treatment_main",
            "post_treatment_finish","post_measurement_rest",
            "post_measurement_load"])
        before=history[4]["observed"]["discharge"]
        after=history[-1]["observed"]["discharge"]
        self.assertEqual(before["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertEqual(after["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertGreater(before["observed_ah"],0.)
        self.assertGreater(after["observed_ah"],0.)
        self.assertNotEqual(before["session_id"],after["session_id"])
        compared=history[-1]["observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABLE_REVIEWED")
        self.assertEqual(len(self.comparison_reviews),1)
        self.assertFalse(compared["automatically_proves_recovery"])
        interventions=compared["intervening_original_steps"]
        self.assertEqual(len(interventions),1)
        self.assertEqual(interventions[0]["stage_id"],"reviewed_desulf")
        self.assertEqual(interventions[0]["method_kind"],
                         "original_reviewed_budgeted_DESULF")
        self.assertEqual(interventions[0]["original_review_id"],self.review_id)
        self.assertTrue(interventions[0][
            "original_budget_retirement_reference"])
        self.assertTrue(interventions[0][
            "original_physical_off_reference"].startswith(
                "execution-port-off:"))
        self.assertFalse(interventions[0]["causal_capacity_recovery_proven"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        return host

    async def run_full_original_four_finish_program(self):
        from runtime.charge.persistence import read_canonical_session
        host=await self.run_four_models_and_two_full_C20()
        original_sid=host._v2_trace_session_id
        self.assertIs(self.paired.path,ChargePath.OPEN)
        waiting=await self.finish_tick(1327.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",waiting.get("log_event",""))
        self.assertIs(self.paired.path,ChargePath.CLOSED)
        ready=await self.finish_tick(1332.,output=False)
        self.assertNotIn("RESEARCH_STOP",ready.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "final_main")
        outcome=await self.finish_one_native(
            host,native_id="final_main",finish_id="final_finish",
            start_at=1332.)
        self.assertIn("final_finish -> disposition",
                      outcome.get("log_event",""))
        terminal=await self.finish_tick(1672.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      terminal.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([e["stage"] for e in history],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "post_measurement_main","post_measurement_finish",
            "reviewed_desulf","post_treatment_main",
            "post_treatment_finish","post_measurement_rest",
            "post_measurement_load","final_main","final_finish",
            "disposition"])
        finishes=[e for e in history if e["stage"].endswith("finish")]
        self.assertEqual(len(finishes),4)
        self.assertEqual(len({e["observed"]["model_finish"][
            "terminal_off_witness"] for e in finishes}),4)
        self.assertEqual(len({e["observed"]["model_finish"][
            "endpoint_off_witness"] for e in finishes}),4)
        self.assertEqual(len({e["observed"]["model_finish"][
            "main_off_witness"] for e in finishes}),4)
        self.assertTrue(all(
            e["observed"]["model_finish"]["watchdog_clear_confirmed"]
            for e in finishes))
        self.assertEqual([x[0] for x in self.edge],["arm","clear"]*4)
        self.assertFalse(host._model_finish_watchdog_armed)
        self.assertEqual(host._v2_trace_session_id,original_sid)
        d11=history[-1]["observed"]["service_disposition"]
        self.assertEqual(d11["original_completed_capacity_visits"],2)
        self.assertEqual(d11["original_verified_treatment_visits"],1)
        self.assertEqual(d11["postcapacity_return_state"],
                         "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED")
        self.assertFalse(d11["requires_model_recharge_before_return"])
        self.assertFalse(d11["chemical_restoration_proven"])
        self.assertFalse(d11["battery_return_to_service_proven"])
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],original_sid)
        self.assertEqual(raw["research_composite_session_v1"][
            "completed_discharge_sessions"].__len__(),2)
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual(len(self.comparison_reviews),1)
        return host

    async def test_four_original_manufacturer_finishes_two_full_C20_DESULF_D11(self):
        host=await self.run_full_original_four_finish_program()
        records=host._research_sequence_cursor.research_stage_history
        compared=records[11]["observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABLE_REVIEWED")
        self.assertFalse(compared["automatically_proves_recovery"])
        self.assertEqual(compared["second_discharge_session"],
                         records[11]["observed"]["discharge"]["session_id"])
        self.assertFalse(records[-1]["observed"]["service_disposition"][
            "may_start_next_charge"])

    async def test_two_full_C20_original_manufacturer_finish_x3_desulf(self):
        host=await self.run_four_models_and_two_full_C20()
        history=host._research_sequence_cursor.research_stage_history
        finishes=[e for e in history if e["stage"].endswith("finish")]
        self.assertEqual(len(finishes),3)
        self.assertEqual(len({e["observed"]["model_finish"][
            "terminal_off_witness"] for e in finishes}),3)
        self.assertEqual([x[0] for x in self.edge],["arm","clear"]*3)

    async def test_two_full_model_finishes_then_budgeted_original_desulf(self):
        host=await self.run_first_recharge_and_original_desulf()
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([item["stage"] for item in history],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "post_measurement_main","post_measurement_finish",
            "reviewed_desulf"])
        self.assertEqual(len([e for e in history if e["stage"].endswith(
            "finish")]),2)

    async def test_real_original_initial_model_finish_and_full_first_C20(self):
        host=await self.run_first_capacity()
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([item["stage"] for item in history],[
            "diagnose","native_main","reviewed_finish","rest","load"])
        self.assertEqual(history[-1]["observed"]["discharge"][
            "finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertEqual([a[0] for a in self.edge],["arm","clear"])
        self.assertEqual(host._research_sequence_cursor.position,5)


if __name__=="__main__":
    import unittest
    unittest.main()
