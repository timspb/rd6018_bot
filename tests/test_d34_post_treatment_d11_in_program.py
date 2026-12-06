"""D34.40 original D18/D11 post-treatment decision in ONE real virtual session.

Reuses original NORMAL and source-qualified R01 Step/port/ledger/OFF,
qualified REST, original current independent matched function and D18 route.
No synthetic physical acceptance or new executor.
"""
from __future__ import annotations

from copy import deepcopy

from battery_registry import record_service_review
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.evidence.functional_comparison import (
    FunctionalMetric,FunctionalMeasurement,ReviewedFunctionalComparison,
)
from application.start_transaction_service import start_profile_transactional_result
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_original_r01_cv_one_start import (
    OriginalOneStartR01,r01_program,
)


def r01_followed_by_independent_d11():
    doc=deepcopy(r01_program())
    doc["id"]="nir_r01_post_treatment_D11"
    after=next(s for s in doc["stages"]
               if s["id"]=="post_desulf_analysis")
    after["method_profile"]={"kind":"function","document":{
        "treatment_stage_id":"reviewed_r01",
        "review_scope":"function:after_r01",
    }}
    after["transitions"]=[
        {"to":"disposition","when":{
            "stage":"post_desulf_analysis","status":"GOAL_REACHED"}},
        {"to":"post_desulf_main"},
    ]
    return doc


def paired_after_r01(battery_id,treatment,wall_base,*,after_value):
    def measure(v,when,ref):
        return FunctionalMeasurement(
            battery_id,FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
            v,.05,wall_base+when,ref,
            "independent:load-method-after-r01",
            "reviewed:charge-and-rest-method",25.,True)
    return ReviewedFunctionalComparison(
        measure(11.8,114.,"independent:before-r01-load"),
        measure(after_value,130.5,"independent:after-rest-r01-load"),
        wall_base+122.5,treatment,
        "reviewed:original-R01-matched-function",
        .1,12.,1.)


class OriginalR01D11InProgramme(OriginalOneStartR01):
    test_adequate_post_normal_function_skips_r01_without_second_on=None
    test_real_original_one_start_normal_r01_rest_and_review=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.research.save(r01_followed_by_independent_d11())
        self.pending.research_program_id="nir_r01_post_treatment_D11"

    async def _to_original_r01_off(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        session=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="reviewed-initial-normal")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:r01-d11-initial",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        self.assertIn("before_desulf_review",(
            await self.tick(113.,output=False)).get("log_event",""))
        await self.tick(114.,output=False)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_model_normal",
            reviewed_at=self.wall_base+115.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",dangerous_defect=False,
                function_reference="independent:still-insufficient",
                history_reference="independent:prior-loss",
                defect_reference="independent:physical-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-clear"))
        self.assertIn("before_desulf_review -> reviewed_r01",(
            await self.tick(116.,output=False)).get("log_event",""))
        start=await self.tick(117.,output=False)
        self.assertNotIn("RESEARCH_STOP",start.get("log_event",""))
        await self.tick(120.,output=True,current=.5)
        await self.tick(121.,output=False)
        advanced=await self.tick(122.,output=False)
        self.assertIn("reviewed_r01 -> post_desulf_rest",
                      advanced.get("log_event",""))
        event=next(x for x in host._research_sequence_cursor.research_stage_history
                   if x["stage"]=="reviewed_r01")
        self.assertEqual(event["outcome"],"GOAL_REACHED")
        source=event["observed"]["model_r01"]
        return host,session,source["budget_retirement_reference"]

    async def _record_after(self,treatment,after_value):
        pair=paired_after_r01(
            "efb-70",treatment,self.wall_base,after_value=after_value)
        return await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_r01",
            reviewed_at=self.wall_base+132.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="confirmed_loss",dangerous_defect=False,
                history_reference="independent:post-r01-original-functional-history",
                defect_reference="independent:post-r01-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-clear",
                functional_comparison=pair))

    async def test_post_r01_independent_adequacy_skips_recovery_and_next_normal(self):
        host,sid,treatment=await self._to_original_r01_off()
        await self.tick(123.,output=False)
        self.assertIn("post_desulf_rest -> post_desulf_analysis",(
            await self.tick(128.,output=False)).get("log_event",""))
        await self._record_after(treatment,12.5)
        await self.tick(133.,output=False)
        assessed=await self.tick(136.,output=False)
        self.assertIn("post_desulf_analysis -> disposition",
                      assessed.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-1]["outcome"],"GOAL_REACHED")
        self.assertEqual(
            history[-1]["observed"]["post_normal_function"]["source"],
            "original_post_treatment_D11")
        finished=await self.tick(137.,output=False)
        self.assertEqual(finished.get("log_event"),"RESEARCH_PROGRAM_FINISHED")
        result=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["service_disposition"]
        self.assertEqual(result["recommended_next_action"],
                         "USE_FOR_REVIEWED_FUNCTION")
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)

    async def test_independently_reviewed_worsening_halts_method_without_new_on(self):
        host,sid,treatment=await self._to_original_r01_off()
        await self.tick(123.,output=False)
        await self.tick(128.,output=False)
        await self._record_after(treatment,11.2)
        await self.tick(133.,output=False)
        stopped=await self.tick(136.,output=False)
        self.assertIn("RESEARCH_STOP",stopped.get("log_event",""))
        self.assertIn("worsening",stopped.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)
        self.assertEqual(host._v2_trace_session_id,sid)

    async def test_still_insufficient_function_uses_only_original_reviewed_normal(self):
        host,sid,treatment=await self._to_original_r01_off()
        await self.tick(123.,output=False)
        await self.tick(128.,output=False)
        await self._record_after(treatment,11.9)
        await self.tick(133.,output=False)
        reviewed=await self.tick(136.,output=False)
        self.assertIn("post_desulf_analysis -> post_desulf_main",
                      reviewed.get("log_event",""))
        event=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(event["outcome"],"NO_EFFECT")
        self.assertEqual(event["observed"]["post_normal_function"][
            "functional_status"],"INSUFFICIENT")
        self.assertEqual(host._v2_trace_session_id,sid)
        # Original NORMAL owns any subsequent ENABLE, not D11 itself.
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)

    async def test_unknown_post_r01_does_not_authorize_another_recovery(self):
        host,sid,treatment=await self._to_original_r01_off()
        await self.tick(123.,output=False)
        await self.tick(128.,output=False)
        await self.tick(133.,output=False)
        undecided=await self.tick(136.,output=False)
        self.assertIn("post_desulf_analysis -> post_desulf_main",
                      undecided.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-1]["outcome"],"COMPLETED")
        self.assertEqual(
            history[-1]["observed"]["post_normal_function"]["functional_status"],
            "UNKNOWN")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)


if __name__=="__main__":
    import unittest
    unittest.main()
