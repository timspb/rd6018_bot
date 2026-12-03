"""D34.18: one ORIGINAL START may skip a redundant second CAPACITY and FINISH.

The analysis route still gives the battery an original independently verified
model charge after the last FULL physical capacity discharge. No NEW START,
no new equipment driver and no artificial chemical efficacy assertion.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from tests.test_d34_post_capacity_passive_recharge import (
    PostCapacityPassiveDecision,reviewed_passive_recharge,
)
from runtime.charge.programs.research_postload_step import (
    postload_step_ids,original_capacity_step_boundary,
)
from runtime.charge.persistence import read_canonical_session
from runtime.charge.strategy.main_current_guard import MainCurrentGuard
from runtime.charge.programs.research_main_epoch import (
    independent_main_epoch_evidence,
)
from application.research_postcapacity_return import (
    original_postcapacity_charge_state,
)


def skip_extra_measurement(version=6):
    document=reviewed_passive_recharge(version)
    method=next(x for x in document["stages"]
                if x["id"]=="post_step_analysis")
    method["transitions"]=[
        {"to":"post_measurement_main",
         "when":{"stage":"bounded_step","status":"GOAL_REACHED"}},
        {"to":"final_main"},
    ]
    return document


class OptionalFinalFullCharge(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await PostCapacityPassiveDecision.asyncSetUp(self)
        self.research.save(skip_extra_measurement(6))
        self.pending.research_program_version=6

    async def asyncTearDown(self):
        await PostCapacityPassiveDecision.asyncTearDown(self)

    def review_model(self,*args,**kwargs):
        return PostCapacityPassiveDecision.review_model(self,*args,**kwargs)

    def review_isolation(self,*args,**kwargs):
        return PostCapacityPassiveDecision.review_isolation(self,*args,**kwargs)

    async def finish_tick(self,*args,**kwargs):
        return await PostCapacityPassiveDecision.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await PostCapacityPassiveDecision.record_original_rest(self,*args,**kwargs)

    async def prepare_original_capacity(self,*args,**kwargs):
        return await PostCapacityPassiveDecision.prepare_original_capacity(self,*args,**kwargs)

    async def start_real_step(self,*args,**kwargs):
        return await PostCapacityPassiveDecision.start_real_step(self,*args,**kwargs)

    async def skip_to_original_final_model(self):
        host=await self.start_real_step()
        for stamp in (545.,550.,555.,560.,565.,570.,575.,580.,585.,590.,595.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            reply=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_main":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"final_main")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history[-3:]],[
            "bounded_step","post_step_rest","post_step_analysis"])
        self.assertEqual(history[-1]["next_stage"],"final_main")
        self.assertEqual(
            history[-1]["condition_evaluations"][0]["status"],"NO_MATCH")
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertNotIn("post_measurement_load",
                         [x["stage"] for x in history])
        doc=self.research.load("nir_model_capacity",6)
        self.assertIsNotNone(postload_step_ids(doc,"final_main"))
        self.assertIsNotNone(original_capacity_step_boundary(
            doc,history,
            host._research_sequence_cursor.completed_discharge_sessions,
            "final_main",session_id=host._v2_trace_session_id))
        saved=read_canonical_session(self.session_file)
        sid=host._v2_trace_session_id
        old=MainCurrentGuard.start(
            session_id=sid,battery_id="efb-70",
            segment_id=sid+":MAIN:first",
            capacity_ah=70.,recipe_initial_current_a=7.)
        replacement=old.next_independent_main(
            segment_id=sid+":MAIN:final_main:1",allowed_current_a=7.)
        self.assertTrue(independent_main_epoch_evidence(
            saved,old,replacement))
        for t in (600.,605.,610.,615.):
            begin=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",begin.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="final_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_main")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        return host

    async def test_real_d18_analytic_no_effect_skips_extra_discharge_and_recharges(self):
        from application.main_finish_continuation import (
            request_main_finish_off,commit_verified_main_off_to_finish)
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation)
        from runtime.ui.telegram.research_program import format_research_program_status
        from application.research_program_read_model import original_research_status

        host=await self.skip_to_original_final_model()
        original_sid=host._v2_trace_session_id
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+650.,
            voltage=14.,current=.2,ah=.15))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+651.)
        running=await self.finish_tick(655.,output=False)
        self.assertNotIn("RESEARCH_STOP",running.get("log_event",""))
        for t in (665.,725.,785.,845.,905.,965.):
            live=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",live.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(967.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "final_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        step=await self.finish_tick(970.,output=False)
        self.assertIn("final_main -> final_finish",step.get("log_event",""))
        step=await self.finish_tick(975.,output=False)
        self.assertIn("final_finish -> disposition",step.get("log_event",""))
        finished=await self.finish_tick(980.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "bounded_step","post_step_rest","post_step_analysis",
            "final_main","final_finish","disposition"])
        outcome=history[-1]["observed"]["service_disposition"]
        self.assertEqual(outcome["original_completed_capacity_visits"],1)
        self.assertEqual(outcome["postcapacity_return_state"],
                         "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED")
        self.assertFalse(outcome["requires_model_recharge_before_return"])
        self.assertFalse(outcome["battery_return_to_service_proven"])
        self.assertFalse(outcome["treatment_causality_proven"])
        self.assertFalse(outcome["may_start_next_charge"])
        self.assertEqual(host._v2_trace_session_id,original_sid)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])
        raw=read_canonical_session(self.session_file)
        ui=original_research_status(raw,session_id=original_sid,battery_id="efb-70")
        self.assertEqual(ui.service_disposition,outcome)
        rendered=format_research_program_status(ui)
        self.assertIn("После CAPACITY выполнен модельный заряд",rendered)
        self.assertNotIn("повторный модельный заряд НЕ ПОДТВЕРЖДЁН",rendered)

    async def test_original_d18_missing_branch_evidence_never_allows_early_recharge(self):
        host=await self.skip_to_original_final_model()
        saved=read_canonical_session(self.session_file)
        original=host._research_sequence_cursor.research_stage_history
        from runtime.charge.programs.research_optional_final_recharge import (
            original_optional_final_charge_path,
        )
        program=self.research.load("nir_model_capacity",6)
        sessions=host._research_sequence_cursor.completed_discharge_sessions
        self.assertIsNotNone(original_optional_final_charge_path(
            program,original,sessions,"final_main",
            session_id=host._v2_trace_session_id))
        for mode in ("no_condition_review","no_step_physical_off",
                     "foreign_passive_session","partial_first_capacity",
                     "wrong_d18_route","wrong_discharge_session",
                     "wrong_first_load_route"):
            damaged=deepcopy(list(original))
            if mode=="no_condition_review":
                damaged[-1]["condition_evaluations"]=[]
            elif mode=="no_step_physical_off":
                damaged[-3]["verified_off_reference"]=None
            elif mode=="foreign_passive_session":
                damaged[-2]["observed"]["last_qualified_measurement"]["session"]="other"
            elif mode=="partial_first_capacity":
                damaged[-4]["observed"]["discharge"]["finalized_result"]="PARTIAL_PROTOCOL_RESULT"
            elif mode=="wrong_d18_route":
                damaged[-1]["next_stage"]="disposition"
            elif mode=="wrong_discharge_session":
                damaged[-4]["discharge_session"]="not-original"
            else:
                # The actual original published D18 CAPACITY→Step edge must
                # match; a fabricated event next_stage cannot grant ON.
                damaged[-4]["next_stage"]="post_step_rest"
            with self.subTest(mode=mode):
                self.assertIsNone(original_optional_final_charge_path(
                    program,damaged,sessions,"final_main",
                    session_id=host._v2_trace_session_id))


if __name__=="__main__":
    import unittest
    unittest.main()
