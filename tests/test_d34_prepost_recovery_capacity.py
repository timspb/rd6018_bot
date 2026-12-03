from __future__ import annotations

"""D34.25 real original one START, baseline C20 -> reviewed DESULF -> repeated C20.

The baseline and the after-treatment C20 MUST each be preceded by an actual
method-complete original NORMAL charge and independent observed REST.
No initial unknown-SOC discharge is ever called full C20. This uses the
original paired BW/XH D18 owner and the original budgeted Step owner.
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from pb_domain import ChargeIntent
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import ScopeLimits,PhaseLimits
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from application.research_desulf_existing_owner import OriginalDesulfBudgetSource
from battery_registry import record_service_review
from tests import test_d34_one_start_original_desulf_budget as desulf
from tests import test_d34_comparable_capacity_cycles as _comparison_base
from tests import test_d34_one_start_original_capacity as _capacity_base


def method_complete_prepost_program(original):
    """Reuse the original two pinned comparable-capacity legs and final recharge."""
    doc=deepcopy(original)
    doc["id"]="nir_model_capacity"
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=35
    stages=doc["stages"]
    pos=next(i for i,s in enumerate(stages)
             if s["id"]=="post_measurement_main")
    after_model=deepcopy(stages[pos])
    after_model["id"]="post_treatment_main"
    treatment=deepcopy(desulf.composite()["stages"][1])
    stages[pos+1:pos+1]=[treatment,after_model]
    return doc


class PrePostComparedWithActualTreatment(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await _capacity_base.OriginalCapacitySingleStart.asyncSetUp(self)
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
            recipe.digest,limits,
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
        self.clock=0.
        self.off_count=0
        self.issued_bounds=0
        self.app._research_desulf_budget_source=OriginalDesulfBudgetSource(
            self.app.execution_port,self.prepare_original_budget)

    async def asyncTearDown(self):
        await _capacity_base.OriginalCapacitySingleStart.asyncTearDown(self)

    def comparison_review(self,*args,**kwargs):
        return _comparison_base.ComparedCapacityCycles.comparison_review(
            self,*args,**kwargs)
    def review_model(self,*args):
        return _capacity_base.OriginalCapacitySingleStart.review_model(self,*args)
    def review_isolation(self,*args):
        return _capacity_base.OriginalCapacitySingleStart.review_isolation(self,*args)
    async def record_original_rest(self,*args,**kwargs):
        return await _capacity_base.OriginalCapacitySingleStart.record_original_rest(
            self,*args,**kwargs)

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
        # Original budget clock belongs to method epoch rather than the
        # preceding 500 s baseline model charge + rest + C20.
        self.clock=max(0.,t-249.)
        return await _capacity_base.OriginalCapacitySingleStart.finish_tick(
            self,t,output=output,current=current)

    async def first_c20(self):
        self.comparison_reviews=[]
        host=await _capacity_base.OriginalCapacitySingleStart.begin_main_only_capacity(
            self,comparative=True,
            program_transform=method_complete_prepost_program)
        self.assertEqual(len(host._research_method_reviews),5)
        for t in (195.,200.,205.,210.,215.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "post_measurement_main"):
                break
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","rest","load"])
        first=history[-1]["observed"]["discharge"]
        self.assertEqual(first["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertGreater(first["observed_ah"],0.)
        return host

    async def execute_original_first_recharge_and_desulf(self):
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        from runtime.charge.runtime.normal_completion import (
            complete_normal_charge,
        )
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import (
            FirstStageAssessment,FirstStageState,
        )
        from runtime.discharge.cdc_interlock import ChargePath
        host=await self.first_c20()
        sid=host._v2_trace_session_id
        closing=await self.finish_tick(220.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",closing.get("log_event",""))
        self.assertEqual(self.paired.path,ChargePath.CLOSED)
        active=await self.finish_tick(225.,output=False)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")
        self.assertIsNone(host._service_review_binding)
        with patch("runtime.charge.session_document_projection.time.time",
                   return_value=self.wall_base+240.):
            complete_normal_charge(
                host,actions={},now=self.wall_base+240.,
                voltage=14.7,current=.2,temp=25.,ah=.15,
                reason="virtual_original_baseline_post_C20_charge")
        project_main_endpoint(
            host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(
                FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(
                AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+240.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:before-recovery",
            observed_at_s=self.wall_base+242.,session_file=self.session_file))
        visited=await self.finish_tick(245.,output=False)
        self.assertIn("post_measurement_main -> reviewed_desulf",
                      visited.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        first=await self.finish_tick(250.,output=False)
        self.assertNotIn("RESEARCH_STOP",first.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertEqual(self.paired.path,ChargePath.CLOSED)
        active=await self.finish_tick(254.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        stopped=await self.finish_tick(255.,output=False)
        self.assertNotIn("RESEARCH_STOP",stopped.get("log_event",""))
        finished=await self.finish_tick(256.,output=False)
        self.assertIn("reviewed_desulf -> post_treatment_main",
                      finished.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history[-3:]],[
            "load","post_measurement_main","reviewed_desulf"])
        self.assertEqual(history[-1]["observed"]["model_desulf"][
            "chemical_effect_qualified"],False)
        self.assertEqual(host._v2_trace_session_id,sid)
        return host

    async def execute_original_after_treatment_model_and_rest(self):
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        from runtime.charge.runtime.normal_completion import (
            complete_normal_charge,
        )
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import (
            FirstStageAssessment,FirstStageState,
        )
        host=await self.execute_original_first_recharge_and_desulf()
        sid=host._v2_trace_session_id
        for t in (260.,263.,266.):
            action=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",action.get("log_event",""))
            if (getattr(host._research_native_stage_binding,"stage_id",None)
                    =="post_treatment_main"):
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_treatment_main")
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_trace_session_id,sid)
        with patch("runtime.charge.session_document_projection.time.time",
                   return_value=self.wall_base+280.):
            complete_normal_charge(
                host,actions={},now=self.wall_base+280.,
                voltage=14.7,current=.2,temp=25.,ah=.23,
                reason="virtual_original_full_model_after_DESULF")
        project_main_endpoint(
            host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(
                FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(
                AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+280.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:post-treatment-model",
            observed_at_s=self.wall_base+282.,session_file=self.session_file))
        visited=await self.finish_tick(285.,output=False)
        self.assertIn("post_treatment_main -> post_rest",
                      visited.get("log_event",""))
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertEqual(charge.physical_off_reference,
                         "execution-port-off:post-treatment-model")
        from runtime.charge.observability.voltage_relaxation import (
            VoltageRelaxationRecorder,
        )
        from tests.test_voltage_relaxation import context,sample as rest_sample
        import database,aiosqlite
        recorder=VoltageRelaxationRecorder()
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            for stamp in (290.,320.,350.):
                pending=await self.finish_tick(stamp,output=False)
                self.assertNotIn("RESEARCH_STOP",pending.get("log_event",""))
                source=context(
                    live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                source["safe_wait_stage"]="Done"
                source["battery_id"]="efb-70"
                await recorder.observe(db,**source)
        advanced=await self.finish_tick(355.,output=False)
        self.assertIn("post_rest -> post_load",
                      advanced.get("log_event",""))
        self.assertTrue(
            host._research_sequence_cursor.pending_capacity_rest.valid_for(
                charge))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(len(self.model_reviews),3)
        return host

    async def second_comparable_capacity(self):
        host=await self.execute_original_after_treatment_model_and_rest()
        sid=host._v2_trace_session_id
        for stamp in (360.,365.,370.,375.,380.,385.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "final_recharge"):
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "final_recharge")
        events=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in events],[
            "diagnose","native_main","rest","load",
            "post_measurement_main","reviewed_desulf",
            "post_treatment_main","post_rest","post_load"])
        before=events[3]["observed"]["discharge"]
        after=events[8]["observed"]["discharge"]
        self.assertEqual(before["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertEqual(after["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertNotEqual(before["session_id"],after["session_id"])
        self.assertGreater(before["observed_ah"],0.)
        self.assertGreater(after["observed_ah"],0.)
        result=events[8]["observed"]["capacity_comparison"]
        self.assertEqual(result["status"],"COMPARABLE_REVIEWED")
        self.assertEqual(result["first_discharge_session"],before["session_id"])
        self.assertEqual(result["second_discharge_session"],after["session_id"])
        self.assertAlmostEqual(result["difference_ah"],
                               after["observed_ah"]-before["observed_ah"])
        self.assertFalse(result["automatically_proves_recovery"])
        self.assertEqual(len(self.comparison_reviews),1)
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        return host

    async def full_original_recovery_comparison_and_final_model(self):
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        from runtime.charge.runtime.normal_completion import (
            complete_normal_charge,
        )
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import (
            FirstStageAssessment,FirstStageState,
        )
        from runtime.discharge.cdc_interlock import ChargePath
        from runtime.charge.persistence import read_canonical_session
        host=await self.second_comparable_capacity()
        original_sid=host._v2_trace_session_id
        self.assertEqual(self.paired.path,ChargePath.OPEN)
        pending=await self.finish_tick(400.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",pending.get("log_event",""))
        self.assertEqual(self.paired.path,ChargePath.CLOSED)
        active=await self.finish_tick(405.,output=False)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "final_recharge")
        with patch("runtime.charge.session_document_projection.time.time",
                   return_value=self.wall_base+420.):
            complete_normal_charge(
                host,actions={},now=self.wall_base+420.,
                voltage=14.7,current=.2,temp=25.,ah=.3,
                reason="virtual_original_final_model_post_after_C20")
        project_main_endpoint(
            host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(
                FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(
                AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+420.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:final-service-model",
            observed_at_s=self.wall_base+422.,session_file=self.session_file))
        advanced=await self.finish_tick(425.,output=False)
        self.assertIn("final_recharge -> disposition",
                      advanced.get("log_event",""))
        finished=await self.finish_tick(430.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      finished.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","rest","load",
            "post_measurement_main","reviewed_desulf",
            "post_treatment_main","post_rest","post_load",
            "final_recharge","disposition"])
        decision=history[-1]["observed"]["service_disposition"]
        self.assertEqual(decision["original_completed_capacity_visits"],2)
        self.assertEqual(decision["original_verified_treatment_visits"],1)
        self.assertEqual(decision["postcapacity_return_state"],
                         "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED")
        self.assertFalse(decision["requires_model_recharge_before_return"])
        self.assertFalse(decision["chemical_restoration_proven"])
        self.assertFalse(decision["battery_return_to_service_proven"])
        self.assertFalse(decision["may_start_next_charge"])
        self.assertEqual(host._v2_trace_session_id,original_sid)
        source=read_canonical_session(self.session_file)
        self.assertEqual(source["v2_trace_session_id"],original_sid)
        self.assertEqual(source["research_composite_session_v1"][
            "completed_discharge_sessions"].__len__(),2)
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual(len(self.comparison_reviews),1)
        return host

    async def test_true_before_after_C20_desulf_with_final_full_recharge(self):
        host=await self.full_original_recovery_comparison_and_final_model()
        history=host._research_sequence_cursor.research_stage_history
        compare=history[8]["observed"]["capacity_comparison"]
        self.assertEqual(compare["status"],"COMPARABLE_REVIEWED")
        self.assertGreater(compare["first_observed_ah"],0.)
        self.assertGreater(compare["second_observed_ah"],0.)
        self.assertFalse(compare["automatically_proves_recovery"])

    async def test_original_two_actual_comparable_c20_with_real_desulf_between(self):
        host=await self.second_comparable_capacity()
        report=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["capacity_comparison"]
        self.assertEqual(
            [x["stage_id"] for x in report["intervening_original_steps"]],
            ["reviewed_desulf"])
        self.assertEqual(
            report["intervening_original_steps"][0]["method_kind"],
            "original_reviewed_budgeted_DESULF")
        self.assertIn("observed_change_assessment",report)
        self.assertEqual(host._research_sequence_cursor.position,9)

    async def test_original_after_treatment_model_recharges_before_second_c20(self):
        host=await self.execute_original_after_treatment_model_and_rest()
        self.assertEqual(host._research_sequence_cursor.position,8)
        self.assertEqual(host._v2_trace_session_id,host._research_session_id)

    async def test_real_baseline_original_c20_recharge_and_budgeted_desulf(self):
        host=await self.execute_original_first_recharge_and_desulf()
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(host._research_sequence_cursor.position,6)

    async def test_real_baseline_original_c20_and_independent_desulf_admission(self):
        host=await self.first_c20()
        from application.research_desulf_existing_owner import (
            reviewed_desulf_stage,
        )
        saved=self.research.load("nir_model_capacity",3)
        self.assertIsNotNone(reviewed_desulf_stage(saved))
        self.assertEqual(
            [x.stage_id for x in host._research_method_reviews],
            ["native_main","post_measurement_main",
             "reviewed_desulf","post_treatment_main","final_recharge"])
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)


if __name__=="__main__":
    import unittest
    unittest.main()
