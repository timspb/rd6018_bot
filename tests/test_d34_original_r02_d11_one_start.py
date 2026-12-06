"""D34.41: positive ORIGINAL R02 Step -> REST -> independent D11 in one START.

This runs the existing budgeted R02 Step/Native/ExecutionPort with canonical
SQLite and original D18; no new charger or estimated restoration metric.
"""
from __future__ import annotations

from copy import deepcopy
from battery_registry import record_service_review
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence, FunctionalAssessment,
)
from runtime.charge.evidence.functional_comparison import (
    FunctionalMeasurement,FunctionalMetric,ReviewedFunctionalComparison,
)
from application.start_transaction_service import start_profile_transactional_result
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from runtime.charge.runtime.normal_completion import complete_normal_charge
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_method_local_normal_desulf_normal import (
    IndependentNormalDesulfNormal,normal_desulf_normal_program,
)


def post_r02_program():
    doc=deepcopy(normal_desulf_normal_program(1,analytics=True))
    doc["id"]="nir_verified_r02_post_treatment_D11"
    after=next(s for s in doc["stages"] if s["id"]=="post_desulf_analysis")
    after["method_profile"]={"kind":"function","document":{
        "treatment_stage_id":"reviewed_desulf",
        "review_scope":"function:after_r02",
    }}
    after["transitions"]=[
        {"to":"disposition","when":{
            "stage":"post_desulf_analysis","status":"GOAL_REACHED"}},
        {"to":"post_desulf_main"},
    ]
    return doc


class OriginalR02D11OneStart(IndependentNormalDesulfNormal):
    test_analytical_pre_and_post_desulf_route_reenters_original_main=None
    test_one_start_complete_original_normal_desulf_normal=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.research.save(post_r02_program())
        self.pending.research_program_id="nir_verified_r02_post_treatment_D11"
        self.pending.research_program_version=1

    async def _reach_r02_rest(self):
        accepted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(accepted.started,accepted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="independent-model-normal")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:r02-first-model",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        self.assertIn("before_desulf_review",(
            await self.tick(113.,output=False)).get("log_event",""))
        await self.tick(114.,output=False)
        self.assertIn("reviewed_desulf",(
            await self.tick(116.,output=False)).get("log_event",""))
        await self.tick(117.,output=False)
        await self.tick(120.,output=True,current=.5)
        await self.tick(121.,output=False)
        retired=await self.tick(122.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_rest",
                      retired.get("log_event",""))
        source=next(x for x in host._research_sequence_cursor.research_stage_history
                    if x["stage"]=="reviewed_desulf")
        result=source["observed"]["model_desulf"]
        self.assertTrue(result["physical_off_witness"].startswith(
            "execution-port-off:"))
        await self.tick(123.,output=False)
        self.assertIn("post_desulf_rest -> post_desulf_analysis",(
            await self.tick(128.,output=False)).get("log_event",""))
        return host,sid,result["budget_retirement_reference"]

    async def _record_comparison(self,reference,after_value):
        def measured(value,when,where):
            return FunctionalMeasurement(
                "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
                value,.05,self.wall_base+when,where,
                "independent:matched-r02-load-protocol",
                "independent:reproducible-charge-rest",25.,True)
        pair=ReviewedFunctionalComparison(
            measured(11.8,114.,"independent:r02-before"),
            measured(after_value,130.5,"independent:r02-after-rest"),
            self.wall_base+122.5,reference,
            "independent:r02-comparison",.1,12.,1.)
        return await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_r02",
            reviewed_at=self.wall_base+132.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="confirmed_loss",
                history_reference="independent:prior-usable-loss",
                dangerous_defect=False,
                defect_reference="independent:inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-complete",
                functional_comparison=pair))

    async def test_real_original_r02_rest_d11_adequacy_finishes_without_extra_on(self):
        host,sid,reference=await self._reach_r02_rest()
        await self._record_comparison(reference,12.5)
        await self.tick(133.,output=False)
        result=await self.tick(136.,output=False)
        self.assertIn("post_desulf_analysis -> disposition",result["log_event"])
        hist=host._research_sequence_cursor.research_stage_history
        self.assertEqual(hist[-1]["outcome"],"GOAL_REACHED")
        self.assertEqual(hist[-1]["observed"]["post_normal_function"]["source"],
                         "original_post_treatment_D11")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)

    async def test_real_original_r02_rest_d11_worsening_halts_method(self):
        host,sid,reference=await self._reach_r02_rest()
        await self._record_comparison(reference,11.2)
        await self.tick(133.,output=False)
        result=await self.tick(136.,output=False)
        self.assertIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertIn("worsening",result.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)
        self.assertEqual(host._v2_trace_session_id,sid)


if __name__=="__main__":
    import unittest
    unittest.main()
