"""D34.41: full ORIGINAL Native MIX physical OFF -> REST -> independent D11.

Reuses previously positive one-START NORMAL/R02/NORMAL/MIX fixture, Native
MIX authority, ExecutionPort verified OFF, D18 history, SQLite review and
matched functional comparison. No hardware commands outside virtual port.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import logging,time

from battery_registry import record_service_review
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.evidence.functional_comparison import (
    FunctionalMeasurement,FunctionalMetric,ReviewedFunctionalComparison,
)
from tests import test_d34_four_method_normal_desulf_mix as original
from tests import test_d34_one_start_original_mix as mixbase
from tests.test_charge_controller_authority import FixedRuntime,analysis_at
from recovery_policy import RecoveryDecision
from signal_analyzer import SignalEvent
from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
from mix_active_authority import MixActiveTimeAuthority
from application.controller_action_execution import execute_controller_action_batch


def post_mix_function_program():
    doc=deepcopy(original.normal_desulf_rest_analysis_normal_mix(1))
    doc["id"]="nir_verified_post_mix_d11"
    index=next(i for i,s in enumerate(doc["stages"])
               if s["id"]=="disposition")
    doc["stages"].insert(index,{
        "id":"post_mix_review","operation":"analysis","working_s":2.,
        "limits":{"max_s":20.},
        "method_profile":{"kind":"function","document":{
            "treatment_stage_id":"reviewed_mix",
            "review_scope":"function:after_mix",
        }},
        "transitions":[
            {"to":"disposition","when":{
                "stage":"post_mix_review","status":"GOAL_REACHED"}},
            {"to":"disposition"},
        ],
    })
    return doc


class OriginalMixD11OneStart(original.IndependentNormalDesulfNormalMix):
    test_normal_desulf_rest_analysis_normal_to_recovery_native=None
    test_full_original_normal_desulf_rest_analysis_normal_mix_d11=None
    test_original_postmix_full_model_recharge_one_start=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.research.save(post_mix_function_program())
        self.pending.research_program_id="nir_verified_post_mix_d11"
        self.pending.research_program_version=1

    async def _reach_real_mix_terminal_and_rest(self):
        host=await self.enter_original_fourth_recovery_native()
        sid=host._v2_trace_session_id
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"d34-41-mix-clock.json",
            monotonic=time.monotonic,wall_time=time.time)
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(analysis_at(
            14000.,voltage=14.7,current=.2,current_min=.2,
            seconds_since_min=10800.))
        await self.tick(180.,output=True,current=.2)
        started=await self.tick(210.,output=True,current=.2)
        self.assertIn("MIX_STARTED",started.get("log_event",""))
        voltage=float(host._v2_target_voltage_v)
        port=self.app.execution_port
        receipt=await port.apply_intent(
            SimpleNamespace(requested_voltage_v=voltage))
        self.assertTrue(receipt.verified)
        await self.tick(225.,output=True,current=.2,mix_voltage=voltage)
        self.assertIsNotNone(host._research_mix_live_proof)
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+230.,voltage=voltage,current=.2,
                        current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        await self.tick(230.,output=True,current=.2,mix_voltage=voltage)
        deadline=230.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+deadline,voltage=voltage,current=.2,
                        current_min=.2,seconds_since_min=7200.))
        off_action=await self.tick(
            deadline,output=True,current=.2,mix_voltage=voltage)
        self.assertTrue(off_action["mix_final_off_proof_required"])
        async def original_physical_off(actions,live,**kwargs):
            result=await port.disable(SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False,final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=result.verified,
                mix_final_off_evidence_id=result.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions=original_physical_off
        await execute_controller_action_batch(
            off_action,mixbase.base.native_at(
                deadline,output=True,current=.2),
            execution_port=port,controller=host,
            battery_v=voltage,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:None,
            logger=logging.getLogger("test:original-mix-d11"))
        self.assertIsNotNone(host._research_mix_completed)
        retired=await self.tick(deadline+5.,output=False)
        self.assertIn("mix_native -> reviewed_mix",
                      retired.get("log_event",""))
        reviewed=await self.tick(deadline+6.,output=False)
        self.assertIn("reviewed_mix -> rest",
                      reviewed.get("log_event",""))
        event=next(x for x in host._research_sequence_cursor.research_stage_history
                   if x["stage"]=="reviewed_mix")
        reference=event["observed"]["model_mix"]["independent_mix_off_witness"]
        self.assertTrue(reference.startswith("execution-port-off:"))
        await self.tick(deadline+11.,output=False)
        return host,sid,deadline,reference

    async def _record_after(self,reference,deadline,after_value):
        def measured(value,when,where):
            return FunctionalMeasurement(
                "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
                value,.05,self.wall_base+when,where,
                "independent:matched-mix-load-protocol",
                "independent:reproducible-charge-rest",25.,True)
        pair=ReviewedFunctionalComparison(
            measured(11.8,170.,"independent:before-mix"),
            measured(after_value,deadline+18.,"independent:after-rest-mix"),
            self.wall_base+deadline+6.5,reference,
            "independent:mix-comparison",.1,12.,1.)
        return await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_mix",
            reviewed_at=self.wall_base+deadline+19.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="confirmed_loss",
                history_reference="independent:prior-usable-loss",
                dangerous_defect=False,
                defect_reference="independent:inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-complete",
                functional_comparison=pair))

    async def test_real_native_mix_rest_d11_adequacy_no_more_on(self):
        host,sid,deadline,reference=await self._reach_real_mix_terminal_and_rest()
        await self._record_after(reference,deadline,12.5)
        route={}
        for delta in (16.,20.,25.,30.):
            route=await self.tick(deadline+delta,output=False)
            self.assertNotIn("RESEARCH_STOP",route.get("log_event",""))
            if "post_mix_review -> disposition" in route.get("log_event",""):
                break
        self.assertIn("post_mix_review -> disposition",
                      route.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(
            history[-1]["outcome"],"GOAL_REACHED",
            history[-1]["observed"]["post_normal_function"])
        self.assertEqual(
            history[-1]["observed"]["post_normal_function"]["source"],
            "original_post_treatment_D11")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),4)


    async def test_real_native_mix_rest_d11_worsening_halts_without_new_on(self):
        host,sid,deadline,reference=await self._reach_real_mix_terminal_and_rest()
        await self._record_after(reference,deadline,11.2)
        result={}
        for delta in (16.,20.,25.,30.):
            result=await self.tick(deadline+delta,output=False)
            if "RESEARCH_STOP" in result.get("log_event",""):
                break
        self.assertIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertIn("worsening",result.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),4)


if __name__=="__main__":
    import unittest
    unittest.main()
