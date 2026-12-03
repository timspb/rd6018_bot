"""D34.31: source-qualified one START short LOAD_TEST -> final model NORMAL.

All stages use original virtual RD/BW/XH owners, D18 history and current
guard. No new physical port or STOP/START controller is introduced.
"""
from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from tests.test_d34_original_load_test_function import (
    OriginalPairedLoadFunction,reviewed_load_function_program,
)
from runtime.charge.programs.research_postload_function_recharge import (
    postload_function_recharge_stages,
    original_postload_function_recharge_boundary,
)
from runtime.charge.persistence import read_canonical_session
from runtime.charge.runtime.normal_completion import complete_normal_charge
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from application.research_postload_obligation import original_postload_obligation
from application.research_program_read_model import original_research_status
from runtime.ui.telegram.research_program import format_research_program_status


def model_recharge_after_function(version=3,*,minimum_v=11.6,
                                  uncertainty_v=.05):
    doc=reviewed_load_function_program(
        version=version,minimum_v=minimum_v,uncertainty_v=uncertainty_v)
    doc["id"]="nir_conditional_post_normal"
    doc["limits"]["max_total_s"]=20000.
    doc["limits"]["max_transitions"]=35
    initial=next(s for s in doc["stages"] if s["id"]=="native_main")
    after=deepcopy(initial)
    after["id"]="post_test_model"
    doc["stages"].insert(-1,after)
    function=next(s for s in doc["stages"]
                  if s["id"]=="before_desulf_review")
    function["transitions"]=[
        {"to":"reviewed_desulf",
         "when":{"stage":function["id"],"status":"NO_EFFECT"}},
        {"to":after["id"]},
    ]
    return doc


class OriginalPostloadRecharge(OriginalPairedLoadFunction):
    # The D34.30 parent already tests the standalone no-recharge decision.
    test_real_original_adequate_load_skips_desulf=None
    test_real_original_insufficient_load_routes_existing_desulf=None
    test_uncertainty_band_does_not_infer_failed_battery=None
    test_tampered_measurement_or_off_does_not_route_desulf=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.research.save(model_recharge_after_function())
        self.research.save(model_recharge_after_function(
            version=4,minimum_v=12.0))
        self.research.save(model_recharge_after_function(
            version=5,minimum_v=11.82))
        self.pending.research_program_version=3

    async def to_recharge(self,version):
        self.pending.research_program_version=version
        host=await self.execute_original_load()
        stage=await self.tick(self.load_end_t+4.,output=False)
        self.assertNotIn("RESEARCH_STOP",stage.get("log_event",""))
        branch="post_test_model" if version in (3,5) else "reviewed_desulf"
        self.assertIn("before_desulf_review -> "+branch,
                      stage.get("log_event",""))
        if version==4:
            # Original reviewed DESULF must actually execute its bounded
            # RESERVE/SET/SETTLE/RETIRE and physically verified R18 OFF.
            for dt in (5.,6.,7.,8.,9.):
                result=await self.tick(self.load_end_t+dt,output=False)
                self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
                if host._research_stage_binding is not None:
                    break
            self.assertIsNotNone(host._research_stage_binding)
            for relative in (1.,2.,3.,4.,5.,6.,7.,8.):
                output=(self.app.execution_port.hass.live["switch"]=="on")
                result=await self.tick(
                    self.load_end_t+dt+relative,
                    output=output,current=.5 if output else 0.)
                self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
                if "reviewed_desulf -> rest" in result.get("log_event",""):
                    break
            self.assertIn("reviewed_desulf -> rest",result.get("log_event",""))
            dt=dt+relative
            for relative in (1.,3.,5.,8.,11.):
                result=await self.tick(
                    self.load_end_t+dt+relative,output=False)
                self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
                if host._research_sequence_cursor.plan.steps[
                        host._research_sequence_cursor.position].reference=="post_test_model":
                    break
            self.assertEqual(host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference,
                "post_test_model")
            self.end_of_branch=self.load_end_t+dt+relative
        else:
            self.end_of_branch=self.load_end_t+4.
        program=self.research.load("nir_conditional_post_normal",version)
        history=host._research_sequence_cursor.research_stage_history
        source=original_postload_function_recharge_boundary(
            program,history,
            host._research_sequence_cursor.completed_discharge_sessions,
            "post_test_model",session_id=host._v2_trace_session_id,
            method_reviews=[m.to_document()
                            for m in host._research_method_reviews])
        self.assertIsNotNone(source,history)
        self.assertEqual(source["stage"],"reviewed_load")
        for dt in (1.,2.,3.,5.,8.):
            outcome=await self.tick(self.end_of_branch+dt,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_test_model":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_test_model")
        self.final_start_t=self.end_of_branch+dt
        self.assertEqual(self.paired.path.value,"CLOSED")
        return host

    async def complete_original_recharge(self,version):
        host=await self.to_recharge(version)
        sid=host._v2_trace_session_id
        complete_normal_charge(
            host,actions={},now=self.wall_base+self.final_start_t+4.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="independent-original-full-model-after-load")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:postload-model",
            observed_at_s=self.wall_base+self.final_start_t+6.,
            session_file=self.session_file))
        move=await self.tick(self.final_start_t+7.,output=False)
        self.assertIn("post_test_model -> disposition",
                      move.get("log_event",""))
        done=await self.tick(self.final_start_t+8.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      done.get("log_event",""))
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],sid)
        history=host._research_sequence_cursor.research_stage_history
        obligation=original_postload_obligation(
            self.research.load("nir_conditional_post_normal",version),history)
        self.assertEqual(obligation.status,
                         "MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED")
        self.assertEqual(obligation.subsequent_model_charge_stage,
                         "post_test_model")
        final=history[-1]["observed"]["service_disposition"]
        self.assertFalse(final["requires_model_recharge_before_return"])
        self.assertFalse(final["battery_return_to_service_proven"])
        self.assertFalse(final["chemical_restoration_proven"])
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        status=original_research_status(
            raw,session_id=sid,battery_id="efb-70")
        display=format_research_program_status(status)
        self.assertIn("Измеренный U под нагрузкой",display)
        return host

    async def test_original_real_function_adequate_then_full_model_return(self):
        host=await self.complete_original_recharge(3)
        stages=[e["stage"] for e in
                host._research_sequence_cursor.research_stage_history]
        self.assertEqual(stages,[
            "diagnose","native_main","preload_rest","reviewed_load",
            "before_desulf_review","post_test_model","disposition"])
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),2)

    async def test_original_real_function_insufficient_then_desulf_and_recharge(self):
        host=await self.complete_original_recharge(4)
        stages=[e["stage"] for e in
                host._research_sequence_cursor.research_stage_history]
        self.assertEqual(stages,[
            "diagnose","native_main","preload_rest","reviewed_load",
            "before_desulf_review","reviewed_desulf","rest",
            "post_test_model","disposition"])
        result=next(e["observed"]["model_desulf"] for e in
                    host._research_sequence_cursor.research_stage_history
                    if e["stage"]=="reviewed_desulf")
        self.assertEqual(result["chemical_effect_qualified"],False)
        self.assertEqual(result["review_id"],self.review_id)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),3)

    async def test_ambiguous_function_recharges_without_unjustified_desulf(self):
        host=await self.complete_original_recharge(5)
        history=host._research_sequence_cursor.research_stage_history
        stage=next(e for e in history if e["stage"]=="before_desulf_review")
        self.assertEqual(stage["outcome"],"COMPLETED")
        self.assertNotIn("reviewed_desulf",[x["stage"] for x in history])

    async def test_original_charge_boundary_rejects_tampered_load_and_analysis(self):
        host=await self.to_recharge(3)
        pinned=self.research.load("nir_conditional_post_normal",3)
        history=host._research_sequence_cursor.research_stage_history
        sessions=host._research_sequence_cursor.completed_discharge_sessions
        method_reviews=[m.to_document() for m in host._research_method_reviews]
        def checked(evidence):
            return original_postload_function_recharge_boundary(
                pinned,evidence,sessions,"post_test_model",
                session_id=host._v2_trace_session_id,
                method_reviews=method_reviews)
        self.assertIsNotNone(checked(history))
        for mode in (
                "lost_load_off","replayed_load_session",
                "lost_bw_off","unqualified_kelvin","foreign_source_epoch",
                "forged_adequate_function","false_route","missing_condition",
                "foreign_rest_session","edited_original_model_off"):
            tampered=deepcopy(list(history))
            load=next(e for e in tampered if e["stage"]=="reviewed_load")
            review=next(e for e in tampered
                        if e["stage"]=="before_desulf_review")
            if mode=="lost_load_off":
                load["observed"]["discharge"]["off_proven"]=False
            elif mode=="replayed_load_session":
                load["discharge_session"]="synthetic:replayed"
            elif mode=="lost_bw_off":
                load["observed"]["discharge"]["bw_off_reference"]=""
            elif mode=="unqualified_kelvin":
                load["observed"]["bw_terminal_measurement"]["quality"]="unknown"
            elif mode=="foreign_source_epoch":
                load["observed"]["bw_terminal_measurement"]["source_epoch"]=""
            elif mode=="forged_adequate_function":
                review["observed"]["post_normal_function"]["reason"]="made-up"
            elif mode=="false_route":
                review["next_stage"]="reviewed_desulf"
            elif mode=="missing_condition":
                review["condition_evaluations"]=[]
            elif mode=="foreign_rest_session":
                rest=next(e for e in tampered if e["stage"]=="preload_rest")
                rest["observed"]["last_qualified_measurement"]["session"]="foreign"
            else:
                model=next(e for e in tampered if e["stage"]=="native_main")
                model["observed"]["native_model_terminal"]["off_witness"]="foreign"
            with self.subTest(mode=mode):
                self.assertIsNone(checked(tampered))

    async def test_recovery_branch_requires_original_step_budget_and_OFF(self):
        host=await self.to_recharge(4)
        pinned=self.research.load("nir_conditional_post_normal",4)
        history=host._research_sequence_cursor.research_stage_history
        sessions=host._research_sequence_cursor.completed_discharge_sessions
        method_reviews=[m.to_document() for m in host._research_method_reviews]
        def checked(evidence,reviews=method_reviews):
            return original_postload_function_recharge_boundary(
                pinned,evidence,sessions,"post_test_model",
                session_id=host._v2_trace_session_id,
                method_reviews=reviews)
        self.assertIsNotNone(checked(history))
        for mode in (
                "lost_method","wrong_retirement","foreign_method_id",
                "missing_desulf_off","pretend_chemical_cure",
                "missing_rest","bypass_desulf","edited_insufficiency"):
            tampered=deepcopy(list(history))
            reviews=method_reviews
            desulf=next(e for e in tampered if e["stage"]=="reviewed_desulf")
            if mode=="lost_method":
                reviews=[]
            elif mode=="wrong_retirement":
                desulf["observed"]["model_desulf"][
                    "budget_retirement_reference"]=""
            elif mode=="foreign_method_id":
                desulf["observed"]["model_desulf"]["review_id"]=-1
            elif mode=="missing_desulf_off":
                desulf["verified_off_reference"]="unknown"
            elif mode=="pretend_chemical_cure":
                desulf["observed"]["model_desulf"]["chemical_effect_qualified"]=True
            elif mode=="missing_rest":
                tampered=[e for e in tampered if e["stage"]!="rest"]
            elif mode=="bypass_desulf":
                review=next(e for e in tampered
                            if e["stage"]=="before_desulf_review")
                review["next_stage"]="post_test_model"
            else:
                review=next(e for e in tampered
                            if e["stage"]=="before_desulf_review")
                review["outcome"]="GOAL_REACHED"
            with self.subTest(mode=mode):
                self.assertIsNone(checked(tampered,reviews))


class PostloadReviewSourceTests(TestCase):
    def test_graph_requires_explicit_functional_branch_and_load(self):
        from runtime.charge.programs.research_program_schema import (
            validate_research_program,
        )
        original=validate_research_program(model_recharge_after_function())
        self.assertIsNotNone(postload_function_recharge_stages(
            original,"post_test_model"))
        for mutation in ("wrong_fallback","force_desulf","different_model",
                         "no_test","wrong_conditional","extra_load"):
            changed=deepcopy(original)
            stages=changed["stages"]
            fn=next(s for s in stages
                    if s["id"]=="before_desulf_review")
            final=next(s for s in stages if s["id"]=="post_test_model")
            if mutation=="wrong_fallback":
                fn["transitions"][-1]={"to":"disposition"}
            elif mutation=="force_desulf":
                fn["transitions"]=[{"to":"reviewed_desulf"}]
            elif mutation=="different_model":
                final["recipe"]["version"]+=1
            elif mutation=="no_test":
                fn["method_profile"]["document"].pop("load_test")
            elif mutation=="wrong_conditional":
                fn["transitions"][0]["when"]["status"]="COMPLETED"
            else:
                stages.insert(-1,deepcopy(stages[3]))
                stages[-2]["id"]="extra_load"
            self.assertIsNone(postload_function_recharge_stages(
                changed,"post_test_model"),mutation)


if __name__=="__main__":
    import unittest
    unittest.main()
