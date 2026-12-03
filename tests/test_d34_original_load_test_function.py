"""D34.30 one START: original Native NORMAL -> passive REST ->
actual paired D18 finite CC LOAD_TEST -> original functional D18 decision.

All BW/XH/ESP samples are synthetic and pass through the EXISTING paired
owner, ExecutionPort and original D18 monitor; not physical acceptance.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict,replace
from unittest import TestCase

from runtime.discharge.program import DischargeProgram
from tests.test_d18_discharge_offline import program as reviewed_d18
from tests.test_d34_single_start_paired_d18 import VirtualOriginalD18PairedOwner
from tests.test_d34_post_normal_function_branch import (
    OriginalPostNormalFunctionDecision,conditional_original_post_normal,
)
from application.start_transaction_service import start_profile_transactional_result
from tests.test_start_transaction_service import FakeMessage
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from runtime.charge.runtime.normal_completion import complete_normal_charge
from runtime.charge.analytics.research_load_test_function import (
    review_original_d18_load_function,
)
from application.research_postload_obligation import original_postload_obligation


def reviewed_load_function_program(version=2,minimum_v=11.6,uncertainty_v=.05):
    doc=conditional_original_post_normal(version)
    # This first positive route completes at D11 after a short load; D11
    # retains the independent post-load charge-state obligation. A new
    # model-charge branch is not pre-granted solely by a load voltage.
    doc["stages"]=[stage for stage in doc["stages"]
                   if stage["id"] not in (
                       "post_desulf_rest","post_desulf_analysis",
                       "post_desulf_main")]
    method=replace(reviewed_d18(DischargeProgram.LOAD_TEST),
                   battery_id="efb-70",method_reference="D18:reviewed:load-function")
    before=next(i for i,s in enumerate(doc["stages"])
                if s["id"]=="before_desulf_review")
    doc["stages"][before:before]=[
        {"id":"preload_rest","operation":"rest",
         "working_s":2.,"limits":{"max_s":25.}},
        {"id":"reviewed_load","operation":"bw_discharge",
         "method_reference":method.method_reference,
         "method_profile":{
             "kind":"d18",
             "document":{**asdict(method),"mode":method.mode.value,
                         "regulation":method.regulation.value}},
         "limits":{"max_s":70.,"discharge_ah":1.,"max_sample_gap_s":12.}},
    ]
    gate=next(s for s in doc["stages"]
              if s["id"]=="before_desulf_review")
    gate["method_profile"]["document"]["load_test"]={
        "stage_id":"reviewed_load",
        "criterion_reference":"reviewed:test-specific-functional-use",
        "minimum_terminal_voltage_v":minimum_v,
        "voltage_uncertainty_v":uncertainty_v,
    }
    doc["limits"]["max_total_s"]=4000.
    doc["limits"]["max_transitions"]=28
    return doc


class OriginalPairedLoadFunction(OriginalPostNormalFunctionDecision):
    # Prior tests verify separately reviewed DIAGNOSTIC registry source.
    # This class now proves independent *measured* original D18 source.
    test_missing_postcharge_review_does_not_invent_recovery=None
    test_adequate_function_skips_specialized_method=None
    test_post_normal_insufficiency_enters_real_budgeted_desulf=None
    test_precharge_or_future_function_review_not_reused=None
    test_new_independent_dangerous_defect_stops_before_desulf=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        from application.guard_execution_owner_lock import GuardExecutionOwnerLock
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=VirtualOriginalD18PairedOwner(self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        self.research.save(reviewed_load_function_program())
        self.pending.research_program_version=2

    async def execute_original_load(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        begin=await self.tick(100.,output=False)
        self.assertIn("native_main",begin.get("log_event",""))
        initial=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="actual-original-model-before-tested-use")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:before-real-load",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        move=await self.tick(113.,output=False)
        self.assertIn("native_main -> preload_rest",move.get("log_event",""))
        rest=await self.tick(114.,output=False)
        self.assertNotIn("RESEARCH_STOP",rest.get("log_event",""))
        restored=await self.tick(116.,output=False)
        self.assertIn("preload_rest -> reviewed_load",
                      restored.get("log_event",""))
        for t in range(117,186,5):
            outcome=await self.tick(float(t),output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if "reviewed_load -> before_desulf_review" in outcome.get("log_event",""):
                break
        self.assertIn("reviewed_load -> before_desulf_review",
                      outcome.get("log_event",""))
        self.load_end_t=float(t)
        history=host._research_sequence_cursor.research_stage_history
        event=history[-1]
        self.assertEqual(event["stage"],"reviewed_load")
        self.assertEqual(event["observed"]["discharge"]["finalized_result"],
                         "PARTIAL")
        self.assertEqual(event["observed"]["discharge"]["reason"],
                         "PROFILE_COMPLETE")
        self.assertTrue(event["observed"]["discharge"]["off_proven"])
        self.assertEqual(event["observed"]["bw_terminal_measurement"][
            "source"],"bw600")
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(host._v2_trace_session_id,sid)
        started=await self.tick(self.load_end_t+1.,output=False)
        self.assertNotIn("RESEARCH_STOP",started.get("log_event",""))
        return host

    async def test_real_original_adequate_load_skips_desulf(self):
        host=await self.execute_original_load()
        advanced=await self.tick(self.load_end_t+4.,output=False)
        self.assertIn("before_desulf_review -> disposition",
                      advanced.get("log_event",""))
        evidence=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["post_normal_function"]
        self.assertEqual(evidence["outcome"],"GOAL_REACHED")
        self.assertEqual(evidence["load_test_evidence"][
            "observed_terminal_voltage_v"],11.8)
        self.assertEqual(evidence["load_test_evidence"][
            "tested_use_reference"],"reviewed:test-specific-functional-use")
        self.assertFalse(evidence["actuator_grant"])
        ended=await self.tick(self.load_end_t+5.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",ended.get("log_event",""))
        state=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["service_disposition"]
        self.assertFalse(state["operational_function_supported"])
        self.assertTrue(state["requires_independent_postload_charge_review"])
        self.assertFalse(state["chemical_restoration_proven"])
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        from runtime.charge.persistence import read_canonical_session
        from application.research_program_read_model import (
            original_research_status,
        )
        from runtime.ui.telegram.research_program import (
            format_research_program_status,
        )
        saved=read_canonical_session(self.session_file)
        status=original_research_status(
            saved,session_id=host._v2_trace_session_id,battery_id="efb-70")
        self.assertEqual(status.post_normal_function["load_test_evidence"][
            "outcome"],"GOAL_REACHED")
        display=format_research_program_status(status)
        self.assertIn("Короткая проба не измеряет C20/CCA",display)
        self.assertIn("Измеренный U под нагрузкой: 11.80 В",display)

    async def test_real_original_insufficient_load_routes_existing_desulf(self):
        # The threshold 12.0 V here is VIRTUAL reviewed use-case evidence,
        # not a chemistry-wide or production default.
        self.research.save(reviewed_load_function_program(
            version=3,minimum_v=12.0))
        self.pending.research_program_version=3
        host=await self.execute_original_load()
        advanced=await self.tick(self.load_end_t+4.,output=False)
        self.assertIn("before_desulf_review -> reviewed_desulf",
                      advanced.get("log_event",""))
        evidence=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["post_normal_function"]
        self.assertEqual(evidence["outcome"],"NO_EFFECT")
        self.assertEqual(evidence["reason"],"reviewed_load_use_case_insufficient")
        self.assertEqual(evidence["review_id"],None)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        # Original DESULF owner must positively CLOSE the XH path before
        # any next RD SET; no independent energy command from analysis.
        for dt in (5.,6.,7.,8.,10.):
            moved=await self.tick(self.load_end_t+dt,output=False)
            self.assertNotIn("RESEARCH_STOP",moved.get("log_event",""))
            if host._service_review_binding is not None:
                break
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertIn("CLOSE_PATH",self.paired.actions)
        self.assertEqual(self.paired.bw.value,"OFF")

    async def test_uncertainty_band_does_not_infer_failed_battery(self):
        self.research.save(reviewed_load_function_program(
            version=3,minimum_v=11.82,uncertainty_v=.05))
        self.pending.research_program_version=3
        host=await self.execute_original_load()
        advanced=await self.tick(self.load_end_t+4.,output=False)
        self.assertIn("before_desulf_review -> disposition",
                      advanced.get("log_event",""))
        evidence=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["post_normal_function"]
        self.assertEqual(evidence["outcome"],"COMPLETED")
        self.assertEqual(evidence["reason"],"load_voltage_near_criterion_uncertain")
        self.assertEqual(self.paired.actions.count("BW_ON"),1)

    async def test_tampered_measurement_or_off_does_not_route_desulf(self):
        host=await self.execute_original_load()
        pinned=self.research.load("nir_conditional_post_normal",2)
        history=list(deepcopy(host._research_sequence_cursor.research_stage_history))
        configuration=next(s for s in pinned["stages"]
                           if s["id"]=="before_desulf_review")[
                               "method_profile"]["document"]
        source=history[-1]
        for field,value in [
            ("source","unqualified"),
            ("quality","uncertain"),
            ("session","foreign-session"),
            ("source_epoch",""),
        ]:
            changed=deepcopy(history)
            changed[-1]["observed"]["bw_terminal_measurement"][field]=value
            result=review_original_d18_load_function(
                pinned,changed,session_id=host._v2_trace_session_id,
                config=configuration)
            self.assertEqual(result.outcome,"COMPLETED")
        changed=deepcopy(history)
        changed[-1]["observed"]["discharge"]["off_proven"]=False
        result=review_original_d18_load_function(
            pinned,changed,session_id=host._v2_trace_session_id,
            config=configuration)
        self.assertEqual(result.outcome,"COMPLETED")
        self.assertFalse(result.to_document()["actuator_grant"])


class OriginalLoadFunctionGraphValidation(TestCase):
    def test_published_load_function_requires_model_rest_and_original_cc_test(self):
        from runtime.charge.programs.research_program_schema import (
            validate_research_program,
        )
        from runtime.charge.programs.research_method_bindings import (
            snapshot_method,
        )
        original=reviewed_load_function_program()
        self.assertEqual(validate_research_program(original)["id"],
                         "nir_conditional_post_normal")
        for mutation in ("no_rest","before_normal","not_load_test",
                         "wrong_operation","unpublished_reviewed_source"):
            damaged=deepcopy(original)
            if mutation=="no_rest":
                damaged["stages"]=[
                    stage for stage in damaged["stages"]
                    if stage["id"]!="preload_rest"]
            elif mutation=="before_normal":
                load=next(s for s in damaged["stages"]
                          if s["id"]=="reviewed_load")
                damaged["stages"].remove(load)
                damaged["stages"].insert(1,load)
            elif mutation=="not_load_test":
                load=next(s for s in damaged["stages"]
                          if s["id"]=="reviewed_load")
                load["method_profile"]["document"]["mode"]="PARTIAL"
            elif mutation=="wrong_operation":
                load=next(s for s in damaged["stages"]
                          if s["id"]=="reviewed_load")
                load["operation"]="capacity"
            else:
                gate=next(s for s in damaged["stages"]
                          if s["id"]=="before_desulf_review")
                gate["method_profile"]["document"]["load_test"][
                    "stage_id"]="another_nonexistent_load"
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                validate_research_program(damaged)

    def test_invalid_use_case_criterion_is_not_a_pinned_method(self):
        from runtime.charge.programs.research_method_bindings import (
            snapshot_method,
        )
        for field,value in (
            ("minimum_terminal_voltage_v",0.),
            ("minimum_terminal_voltage_v",float("nan")),
            ("voltage_uncertainty_v",0.),
            ("voltage_uncertainty_v",float("inf")),
            ("criterion_reference",""),
        ):
            stage=next(s for s in reviewed_load_function_program()["stages"]
                       if s["id"]=="before_desulf_review")
            stage["method_profile"]["document"]["load_test"][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                snapshot_method(stage,None,battery_id="efb-70")


if __name__=="__main__":
    import unittest
    unittest.main()
