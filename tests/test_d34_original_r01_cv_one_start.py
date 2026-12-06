"""D34.39: original ONE START through real virtual NORMAL + independently
reviewed R01 finite-CV Step, original SQLite budget/ExecutionPort/OFF, REST/D18.
No numeric R01 setpoint is a production model prescription.
"""
from __future__ import annotations

from copy import deepcopy
from unittest import IsolatedAsyncioTestCase

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import ScopeLimits,PhaseLimits
from battery_registry import record_service_review
from tests import test_d34_method_local_normal_desulf_normal as original
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from application.start_transaction_service import start_profile_transactional_result
from tests.test_start_transaction_service import FakeMessage


def r01_program():
    doc=original.normal_desulf_normal_program(1,analytics=True)
    doc["id"]="nir_verified_r01_cv"
    stage=next(s for s in doc["stages"] if s["id"]=="reviewed_desulf")
    stage["id"]="reviewed_r01"
    stage["operation"]="step"
    stage["recovery_method"]="R01"
    stage["recipe"]={"name":"nir_r01_cv","version":1}
    stage["method_profile"]={"kind":"step","document":dict(stage["recipe"])}
    stage["method_reference"]="independent:reviewed-limited-cv"
    stage["completion"]={"goal":{"all":[
        {"field":"is_cv","op":"gte","value":1.,
         "source":"native_rd","max_gap_s":10.},
        {"field":"current_a","op":"lte","value":0.6,
         "source":"native_rd","max_gap_s":10.},
    ]}}
    stage["limits"]["voltage_v"]=16.5
    gate=next(x for x in doc["stages"]
              if x["id"]=="before_desulf_review")
    gate["working_s"]=2.
    gate["method_profile"]={"kind":"function","document":{
        "charge_stage_id":"native_main",
        "review_scope":"function:after_model_normal"}}
    gate["transitions"]=[
        {"to":"reviewed_r01","when":{
            "stage":"before_desulf_review","status":"NO_EFFECT"}},
        {"to":"disposition"},
    ]
    for other in doc["stages"]:
        for edge in other.get("transitions",()):
            if edge["to"]=="reviewed_desulf":
                edge["to"]="reviewed_r01"
    return doc


def r01_recipe():
    return {"id":"nir_r01_cv","version":1,"steps":[
        {"action":"set","params":{"voltage_v":14.7,"current_a":0.5},
         "until":{"current_lte":0.6},"timeout_seconds":10.},
        {"action":"off","params":{},"until":{"after_seconds":1.}},
    ]}


class R01IndependentDecisionAdmission(__import__("unittest").TestCase):
    def test_r01_requires_conditional_independent_post_normal_insufficiency(self):
        from runtime.charge.programs.research_program_schema import (
            validate_research_program)
        doc=r01_program()
        gate=next(x for x in doc["stages"]
                  if x["id"]=="before_desulf_review")
        gate["transitions"]=[{"to":"reviewed_r01"}]
        with self.assertRaisesRegex(ValueError,"post-NORMAL insufficiency"):
            validate_research_program(doc)


class OriginalOneStartR01(original.IndependentNormalDesulfNormal):
    test_analytical_pre_and_post_desulf_route_reenters_original_main=None
    test_one_start_complete_original_normal_desulf_normal=None

    async def asyncSetUp(self):
        await original.IndependentNormalDesulfNormal.asyncSetUp(self)
        self.step_library.save(r01_recipe())
        recipe=self.step_library.load("nir_r01_cv",1)
        domain=DesulfationResearchDomain(
            "independent:R01-CV-envelope",16.5,1.,90.,.1,1.5)
        limits=ScopeLimits(domain,150.,2)
        budget=ReviewedBudgetPlan(
            recipe.digest,limits,(PhaseLimits("step:0",limits),),
            ("step:0",),"independent:R01-budget")
        self.r01_review=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_r01_cv:1",reviewed_at=985.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",
                dangerous_defect=False,
                function_reference="independent:after-normal-inadequate",
                history_reference="independent:post-normal-deficit",
                method_reference="independent:reviewed-limited-cv",
                domain_reference=domain.evidence_reference,
                defect_reference="independent:physical-inspection",
                desulfation_domain=domain,
                reviewed_budget=budget))
        self.research.save(r01_program())
        self.pending.research_program_id="nir_verified_r01_cv"
        self.pending.research_program_version=1

    async def asyncTearDown(self):
        await original.IndependentNormalDesulfNormal.asyncTearDown(self)

    async def tick(self,*args,**kwargs):
        return await original.IndependentNormalDesulfNormal.tick(self,*args,**kwargs)

    async def test_adequate_post_normal_function_skips_r01_without_second_on(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="reviewed-normal-complete-no-R01-need")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:r01-unneeded",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        self.assertIn("before_desulf_review",(
            await self.tick(113.,output=False)).get("log_event",""))
        await self.tick(114.,output=False)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_model_normal",
            reviewed_at=self.wall_base+115.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.ADEQUATE,
                history_kind="unknown",dangerous_defect=False,
                function_reference="independent:application-tested-adequate",
                defect_reference="independent:physical-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:full-charge-clear"))
        route=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> disposition",
                      route.get("log_event",""))
        completed=await self.tick(117.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      completed.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual([x["stage"] for x in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","before_desulf_review",
                          "disposition"])
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)
        self.assertIsNone(host._research_r01_completed
                          if hasattr(host,"_research_r01_completed") else None)

    async def test_real_original_one_start_normal_r01_rest_and_review(self):
        result=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(result.started,result)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        first=await self.tick(100.,output=False)
        self.assertIn("native_main",first.get("log_event",""))
        await self.tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original-model-complete-before-R01")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:r01-initial-model",
            observed_at_s=self.wall_base+112.,
            session_file=self.session_file))
        self.assertIn("before_desulf_review",(
            await self.tick(113.,output=False)).get("log_event",""))
        await self.tick(114.,output=False)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_model_normal",
            reviewed_at=self.wall_base+115.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",
                dangerous_defect=False,
                function_reference="independent:post-normal-load",
                history_reference="independent:post-normal-deficit",
                defect_reference="independent:physical-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:post-normal-charge-clear"))
        routed=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> reviewed_r01",
                      routed.get("log_event",""))
        start=await self.tick(117.,output=False)
        self.assertNotIn("RESEARCH_STOP",start.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.r01_review)
        self.assertEqual(host._v2_trace_session_id,sid)
        active=await self.tick(120.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        await self.tick(121.,output=False)
        retired=await self.tick(122.,output=False)
        self.assertIn("reviewed_r01 -> post_desulf_rest",
                      retired.get("log_event",""))
        completed=next(x for x in host._research_sequence_cursor.research_stage_history
                       if x["stage"]=="reviewed_r01")
        source=completed["observed"]["model_r01"]
        self.assertEqual(completed["outcome"],"GOAL_REACHED")
        self.assertEqual(source["review_id"],self.r01_review)
        self.assertTrue(source["budget_retirement_reference"])
        self.assertTrue(source["physical_off_witness"].startswith(
            "execution-port-off:"))
        self.assertIsNone(host._service_review_binding)
        self.assertFalse(source["chemical_effect_qualified"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)
        for t in (123.,128.,130.,133.,136.):
            passive=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",passive.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "post_desulf_main"):
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "post_desulf_main")
        second=await self.tick(139.,output=False)
        self.assertNotIn("RESEARCH_STOP",second.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        complete_normal_charge(
            host,actions={},now=self.wall_base+149.,
            voltage=14.7,current=.7,temp=25.,ah=.18,
            reason="post-r01-second-model-normal-completed")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:post-r01-recharge",
            observed_at_s=self.wall_base+150.,session_file=self.session_file))
        self.assertIn("post_desulf_main -> rest",(
            await self.tick(152.,output=False)).get("log_event",""))
        for t in (153.,156.,160.,165.,170.,175.):
            done=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",done.get("log_event",""))
            if done.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertEqual(done.get("log_event"),"RESEARCH_PROGRAM_FINISHED")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","before_desulf_review",
            "reviewed_r01","post_desulf_rest","post_desulf_analysis",
            "post_desulf_main","rest","disposition"])
        outcome=history[-1]["observed"]["service_disposition"]
        self.assertEqual(outcome["original_verified_treatment_visits"],1)
        self.assertFalse(outcome["chemical_restoration_proven"])
        self.assertFalse(outcome["may_start_next_charge"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),3)
        from runtime.charge.persistence import read_canonical_session
        from application.research_program_read_model import (
            original_research_status,
        )
        saved=read_canonical_session(self.session_file)
        status=original_research_status(
            saved,session_id=sid,battery_id="efb-70")
        self.assertIsNotNone(status)
        self.assertEqual(
            [x[0] for x in status.completed_physical_treatments],["R01"])


if __name__=="__main__":
    import unittest
    unittest.main()
