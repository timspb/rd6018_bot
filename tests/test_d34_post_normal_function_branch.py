"""D34.28: original D18 decision after real virtual NORMAL physical OFF.

A current independent *postcharge* diagnostic assessment chooses between
skipping specialty recovery and invoking the original previously reviewed
budgeted DESULF. Missing/stale reviews never mean chemical insufficiency.
"""
from __future__ import annotations

from copy import deepcopy

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence,
)
from battery_registry import record_service_review
from tests import test_d34_method_local_normal_desulf_normal as original
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from application.start_transaction_service import start_profile_transactional_result
from tests.test_start_transaction_service import FakeMessage


FUNCTION_SCOPE="function:after_model_normal"


def conditional_original_post_normal(version=1):
    doc=original.normal_desulf_normal_program(version,analytics=True)
    doc["id"]="nir_conditional_post_normal"
    stage=next(s for s in doc["stages"]
               if s["id"]=="before_desulf_review")
    stage["working_s"]=2.
    stage["method_profile"]={
        "kind":"function",
        "document":{"charge_stage_id":"native_main",
                    "review_scope":FUNCTION_SCOPE},
    }
    stage["transitions"]=[
        {"to":"reviewed_desulf",
         "when":{"stage":stage["id"],"status":"NO_EFFECT"}},
        {"to":"disposition"},
    ]
    return doc


class IntraProgrammeFunctionGateTests(__import__("unittest").TestCase):
    def test_unknown_or_adequate_function_never_falls_through_to_recovery(self):
        from runtime.charge.programs.research_program_routing import (
            route_reviewed_stage,
        )
        for outcome in ("COMPLETED", "GOAL_REACHED", "NO_EFFECT"):
            with self.subTest(outcome=outcome):
                doc=conditional_original_post_normal()
                gate=next(stage for stage in doc["stages"]
                          if stage["id"]=="before_desulf_review")
                # Simulate a published programme that has a fallback
                # straight into the independently reviewed DESULF.
                # A fallback is not permission to treat an UNKNOWN or
                # already-sufficient battery.
                gate["transitions"]=[{"to":"reviewed_desulf"}]
                decision=route_reviewed_stage(
                    doc,current_stage="before_desulf_review",outcome=outcome,
                    visits={"diagnose":1,"native_main":1,
                            "before_desulf_review":1},
                    stage_results={"native_main":"COMPLETED"},
                    samples=(),now_s=120.,
                    stage_elapsed_s=2.,program_elapsed_s=20.)
                if outcome=="NO_EFFECT":
                    self.assertEqual(decision.status,"NEXT_REVIEWED_STAGE")
                    self.assertEqual(decision.next_stage,"reviewed_desulf")
                else:
                    self.assertEqual(decision.status,"STOP_AND_REVIEW")
                    self.assertIsNone(decision.next_stage)

class OriginalPostNormalFunctionDecision(
        original.IndependentNormalDesulfNormal):
    # The inherited scenarios assume an unconditional original DESULF
    # programme; this class publishes and tests an alternative branch.
    test_analytical_pre_and_post_desulf_route_reenters_original_main = None
    test_one_start_complete_original_normal_desulf_normal = None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.research.save(conditional_original_post_normal())
        self.pending.research_program_id="nir_conditional_post_normal"
        self.pending.research_program_version=1

    async def to_post_normal_analysis(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertIn("native_main",(await self.tick(
            100.,output=False)).get("log_event",""))
        initial=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original_model_completed_before_functional_assessment")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:conditional-normal",
            observed_at_s=self.wall_base+112.,
            session_file=self.session_file))
        move=await self.tick(113.,output=False)
        self.assertIn("native_main -> before_desulf_review",
                      move.get("log_event",""))
        entered=await self.tick(114.,output=False)
        self.assertNotIn("RESEARCH_STOP",entered.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
        return host

    async def record_post_normal(self,function,*,when=115.,defect=False,
                                 charge_needed=False,reference=None):
        return await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope=FUNCTION_SCOPE,
            reviewed_at=self.wall_base+when,
            evidence=ServiceReviewEvidence(
                function=function,
                function_reference=(
                    reference if reference is not None
                    else "independent:actual-postcharge-functional-test"),
                history_kind="confirmed_loss",
                history_reference="independent:post-normal-history",
                dangerous_defect=defect,
                defect_reference="independent:physical-defect-review",
                ordinary_charge_needed=charge_needed,
                charge_need_reference="independent:postcharge-need"))

    async def test_missing_postcharge_review_does_not_invent_recovery(self):
        host=await self.to_post_normal_analysis()
        route=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> disposition",
                      route.get("log_event",""))
        analysis=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(analysis["outcome"],"COMPLETED")
        self.assertEqual(analysis["observed"]["post_normal_function"][
            "reason"],"no_current_post_normal_function_review")
        completed=await self.tick(117.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      completed.get("log_event",""))
        self.assertEqual([e["stage"] for e in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","before_desulf_review",
                          "disposition"])
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)

    async def test_adequate_function_skips_specialized_method(self):
        host=await self.to_post_normal_analysis()
        rid=await self.record_post_normal(FunctionalAssessment.ADEQUATE)
        route=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> disposition",
                      route.get("log_event",""))
        analysis=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(analysis["outcome"],"GOAL_REACHED")
        self.assertEqual(analysis["condition_evaluations"][0]["status"],
                         "NO_MATCH")
        self.assertEqual(analysis["observed"]["post_normal_function"][
            "review_id"],rid)
        completed=await self.tick(117.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      completed.get("log_event",""))
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
        self.assertFalse(host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["service_disposition"]["chemical_restoration_proven"])
        from runtime.charge.persistence import read_canonical_session
        from application.research_program_read_model import original_research_status
        from runtime.ui.telegram.research_program import (
            format_research_program_status,
        )
        saved=read_canonical_session(self.session_file)
        status=original_research_status(
            saved,session_id=host._v2_trace_session_id,battery_id="efb-70")
        self.assertEqual(status.post_normal_function["outcome"],"GOAL_REACHED")
        display=format_research_program_status(status)
        self.assertIn("Решение после штатного заряда",display)
        self.assertIn("восстановительное воздействие пропущено",display)

    async def test_post_normal_insufficiency_enters_real_budgeted_desulf(self):
        host=await self.to_post_normal_analysis()
        rid=await self.record_post_normal(FunctionalAssessment.INSUFFICIENT)
        route=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> reviewed_desulf",
                      route.get("log_event",""))
        analysis=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(analysis["outcome"],"NO_EFFECT")
        self.assertEqual(analysis["condition_evaluations"][0]["status"],
                         "MATCH")
        self.assertEqual(analysis["observed"]["post_normal_function"][
            "review_id"],rid)
        source=await self.tick(117.,output=False)
        self.assertNotIn("RESEARCH_STOP",source.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),2)
        ongoing=await self.tick(120.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        settling=await self.tick(121.,output=False)
        self.assertNotIn("RESEARCH_STOP",settling.get("log_event",""))
        retired=await self.tick(122.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_rest",
                      retired.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        for t in (123.,128.,130.,133.,136.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            step=host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference
            if step=="post_desulf_main":
                break
        self.assertEqual(step,"post_desulf_main")
        next_charge=await self.tick(139.,output=False)
        self.assertNotIn("RESEARCH_STOP",next_charge.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        self.assertEqual(host._v2_trace_session_id,
                         host._research_session_id)
        # Second complete ORIGINAL model charge, original physical terminal
        # and final D11, still one START. The source does NOT infer a
        # successful electrochemical restoration.
        complete_normal_charge(
            host,actions={},now=self.wall_base+149.,
            voltage=14.7,current=.7,temp=25.,ah=.18,
            reason="post-recovery-full-original-model-charge")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:conditional-recharge",
            observed_at_s=self.wall_base+150.,
            session_file=self.session_file))
        last=await self.tick(152.,output=False)
        self.assertIn("post_desulf_main -> rest",
                      last.get("log_event",""))
        for t in (153.,156.,160.,165.,170.,175.):
            finished=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",finished.get("log_event",""))
            if finished.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      finished.get("log_event",""))
        self.assertEqual([x["stage"] for x in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","before_desulf_review",
                          "reviewed_desulf","post_desulf_rest",
                          "post_desulf_analysis","post_desulf_main","rest",
                          "disposition"])
        final=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["service_disposition"]
        self.assertFalse(final["chemical_restoration_proven"])
        self.assertFalse(final["may_start_next_charge"])

    async def test_precharge_or_future_function_review_not_reused(self):
        from application.research_post_normal_function import (
            assess_original_post_normal_function,
        )
        host=await self.to_post_normal_analysis()
        published=self.research.load("nir_conditional_post_normal",1)
        stage=next(s for s in published["stages"]
                   if s["id"]=="before_desulf_review")
        await self.record_post_normal(FunctionalAssessment.INSUFFICIENT,
                                      when=105.)
        stale=await assess_original_post_normal_function(
            program=published,
            history=host._research_sequence_cursor.research_stage_history,
            analysis_stage=stage,session_id=host._v2_trace_session_id,
            now_wall_s=self.wall_base+116.)
        self.assertEqual(stale.outcome,"COMPLETED")
        await self.record_post_normal(FunctionalAssessment.INSUFFICIENT,
                                      when=120.)
        future=await assess_original_post_normal_function(
            program=published,
            history=host._research_sequence_cursor.research_stage_history,
            analysis_stage=stage,session_id=host._v2_trace_session_id,
            now_wall_s=self.wall_base+116.)
        self.assertEqual(future.outcome,"COMPLETED")
        broken=list(deepcopy(host._research_sequence_cursor.research_stage_history))
        broken[-1]["observed"]["native_model_terminal"]["off_witness"]="forged"
        with self.assertRaises(ValueError):
            await assess_original_post_normal_function(
                program=published,
                history=broken,analysis_stage=stage,
                session_id=host._v2_trace_session_id,
                now_wall_s=self.wall_base+116.)

    async def test_new_independent_dangerous_defect_stops_before_desulf(self):
        host=await self.to_post_normal_analysis()
        await self.record_post_normal(FunctionalAssessment.INSUFFICIENT,
                                      defect=True)
        denied=await self.tick(116.,output=False)
        self.assertIn("RESEARCH_STOP",denied.get("log_event",""))
        self.assertIn("dangerous_defect",denied.get("log_event",""))
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
        self.assertTrue(host._research_sequence_cursor.halted)


if __name__=="__main__":
    import unittest
    unittest.main()
