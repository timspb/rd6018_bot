"""D34.32: TWO real original model FINISH owner epochs surrounding D18 LOAD_TEST.

Synthetic RD/BW/XH and original edge watchdog only. No node104/ESP access,
no invented model FINISH or SECOND START. Recover only by pre-reviewed DESULF.
"""
from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from application.main_finish_continuation import (
    request_main_finish_off, commit_verified_main_off_to_finish,
)
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from application.start_transaction_service import start_profile_transactional_result
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.research_postload_obligation import original_postload_obligation
from runtime.charge.persistence import read_canonical_session
from runtime.charge.programs.research_postload_function_recharge import (
    postload_function_recharge_stages,
    original_postload_function_recharge_boundary,
)
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_postload_function_model_recharge import (
    model_recharge_after_function,
)
from tests.test_d34_single_start_paired_d18 import VirtualOriginalD18PairedOwner
from tests.test_d34_single_start_manufacturer_finish import composed_finish
from tests.test_d34_method_local_finish_desulf_finish import (
    ManufacturerFinishDesulfManufacturerFinish,
)


def actual_two_finishes(version=1, *, minimum_v=11.6):
    doc=model_recharge_after_function(version=version,minimum_v=minimum_v)
    doc["id"]="nir_load_manufacturer_finish"
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=42
    maker=composed_finish(1)["stages"][2]
    first=deepcopy(maker)
    first["id"]="initial_finish"
    last=deepcopy(maker)
    last["id"]="final_finish"
    stages=doc["stages"]
    for charge_id,finish in (
            ("native_main",first),("post_test_model",last)):
        index=next(i for i,s in enumerate(stages) if s["id"]==charge_id)
        stages[index]["limits"]["max_s"]=5000.
        stages.insert(index+1,finish)
    return doc


class ManufacturerLoadGraph(TestCase):
    def test_exact_published_finish_pairs_and_function_route(self):
        from runtime.charge.programs.research_program_schema import (
            validate_research_program,
        )
        doc=validate_research_program(actual_two_finishes())
        path=postload_function_recharge_stages(doc,"post_test_model")
        self.assertIsNotNone(path)
        self.assertEqual(path.initial_finish["id"],"initial_finish")
        self.assertEqual(path.final_finish["id"],"final_finish")
        for defect in ("no_first_finish","no_last_finish","other_revision",
                       "bad_first_edge","bad_last_edge"):
            broken=deepcopy(doc)
            stages=broken["stages"]
            first=next(s for s in stages if s["id"]=="initial_finish")
            last=next(s for s in stages if s["id"]=="final_finish")
            if defect=="no_first_finish":
                stages.remove(first)
            elif defect=="no_last_finish":
                stages.remove(last)
            elif defect=="other_revision":
                last["method_profile"]["document"]["max_wall_s"]+=1
            elif defect=="bad_first_edge":
                first["transitions"]=[{"to":"reviewed_load"}]
            else:
                last["method_reference"]="other-factory-method"
            with self.subTest(defect=defect):
                self.assertIsNone(postload_function_recharge_stages(
                    broken,"post_test_model"))


class OriginalModelFinishLoadReturn(ManufacturerFinishDesulfManufacturerFinish):
    test_real_model_finish_desulf_model_finish_same_original_start=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=VirtualOriginalD18PairedOwner(self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        for version,minimum in ((1,11.6),(2,12.0),(3,11.82)):
            self.research.save(actual_two_finishes(version,minimum_v=minimum))
        self.pending.research_program_id="nir_load_manufacturer_finish"
        self.pending.research_program_version=1

    async def model_finish_at(self,host,start_t,*,native_id,finish_id,after_id):
        """Actual original D08 MAIN OFF -> FINISH edge -> watch -> R18 OFF."""
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+start_t+5.,
            voltage=14.,current=.2,ah=.12))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+start_t+6.)
        begin=await self.finish_tick(start_t+10.,output=False)
        self.assertNotIn("RESEARCH_STOP",begin.get("log_event",""))
        for offset in (20.,80.,140.,200.,260.,320.):
            ongoing=await self.finish_tick(
                start_t+offset,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        actual=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return actual(controller,witness=witness,
                          observed_at_s=observed_at_s,
                          session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(start_t+322.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        result=host._research_finish_completion
        self.assertEqual(result.native_stage_id,native_id)
        self.assertEqual(result.finish_stage_id,finish_id)
        self.assertTrue(result.watchdog_clear_confirmed)
        self.assertEqual(len({
            result.main_off_witness,result.endpoint_off_witness,
            result.terminal_off_witness}),3)
        method=await self.finish_tick(start_t+325.,output=False)
        self.assertIn(native_id+" -> "+finish_id,
                      method.get("log_event",""))
        finished=await self.finish_tick(start_t+330.,output=False)
        self.assertIn(finish_id+" -> "+after_id,
                      finished.get("log_event",""))
        return result

    async def initial_real_finished_load(self,version):
        self.pending.research_program_version=version
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        start=await self.finish_tick(100.,output=False)
        self.assertIn("native_main",start.get("log_event",""))
        opened=await self.finish_tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",opened.get("log_event",""))
        initial=await self.model_finish_at(
            host,100.,native_id="native_main",finish_id="initial_finish",
            after_id="preload_rest")
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        last=None
        for t in range(435,525,5):
            last=await self.finish_tick(float(t),output=False)
            self.assertNotIn("RESEARCH_STOP",last.get("log_event",""))
            history=host._research_sequence_cursor.research_stage_history
            if history and history[-1].get("stage")=="reviewed_load":
                self.load_end_t=float(t)
                break
        else:
            self.fail("no actual paired BW/XH finite LOAD_TEST terminal")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-1]["observed"]["discharge"][
            "finalized_result"],"PARTIAL")
        self.assertTrue(history[-1]["observed"]["discharge"]["off_proven"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        return host,initial

    async def enter_second_normal(self,version):
        host,first=await self.initial_real_finished_load(version)
        # One ANALYSIS visit; the positive and uncertain route omit DESULF.
        for dt in (1.,3.,5.,8.):
            result=await self.finish_tick(self.load_end_t+dt,output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
            stages=host._research_sequence_cursor.research_stage_history
            if stages and stages[-1]["stage"]=="before_desulf_review":
                break
        self.assertEqual(stages[-1]["stage"],"before_desulf_review")
        branch="post_test_model" if version in (1,3) else "reviewed_desulf"
        self.assertEqual(stages[-1]["next_stage"],branch)
        end_t=self.load_end_t+dt
        if version==2:
            for delta in (1.,2.,3.,4.,5.):
                outcome=await self.finish_tick(end_t+delta,output=False)
                self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
                if host._research_stage_binding is not None:
                    break
            self.assertIsNotNone(host._research_stage_binding)
            for further in (1.,2.,3.,4.,5.,6.,7.,8.):
                active=self.app.execution_port.hass.live["switch"]=="on"
                outcome=await self.finish_tick(
                    end_t+delta+further,
                    output=active,current=.5 if active else 0.)
                self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
                if "reviewed_desulf -> rest" in outcome.get("log_event",""):
                    break
            self.assertIn("reviewed_desulf -> rest",
                          outcome.get("log_event",""))
            end_t=end_t+delta+further
            for extra in (1.,3.,5.,8.,11.):
                outcome=await self.finish_tick(end_t+extra,output=False)
                self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
                if host._research_sequence_cursor.plan.steps[
                        host._research_sequence_cursor.position].reference=="post_test_model":
                    break
            end_t=end_t+extra
        pinned=self.research.load("nir_load_manufacturer_finish",version)
        source=original_postload_function_recharge_boundary(
            pinned,host._research_sequence_cursor.research_stage_history,
            host._research_sequence_cursor.completed_discharge_sessions,
            "post_test_model",session_id=host._v2_trace_session_id,
            method_reviews=[m.to_document()
                            for m in host._research_method_reviews])
        self.assertIsNotNone(source)
        for dt in (1.,2.,3.,5.,8.):
            entered=await self.finish_tick(end_t+dt,output=False)
            self.assertNotIn("RESEARCH_STOP",entered.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None
                       )=="post_test_model":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_test_model")
        self.final_start_t=end_t+dt
        self.assertEqual(self.paired.path.value,"CLOSED")
        return host,first

    async def complete_double_finish(self,version):
        host,first=await self.enter_second_normal(version)
        sid=host._v2_trace_session_id
        second=await self.model_finish_at(
            host,self.final_start_t,native_id="post_test_model",
            finish_id="final_finish",after_id="disposition")
        finished=None
        for dt in (331.,335.,340.):
            finished=await self.finish_tick(
                self.final_start_t+dt,output=False)
            self.assertNotIn("RESEARCH_STOP",finished.get("log_event",""))
            if "RESEARCH_PROGRAM_FINISHED" in finished.get("log_event",""):
                break
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      finished.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],[
            "arm","clear","arm","clear"])
        self.assertEqual(len({
            first.main_off_witness,first.endpoint_off_witness,
            first.terminal_off_witness,
            second.main_off_witness,second.endpoint_off_witness,
            second.terminal_off_witness}),6)
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],sid)
        history=host._research_sequence_cursor.research_stage_history
        obligation=original_postload_obligation(
            self.research.load("nir_load_manufacturer_finish",version),history)
        self.assertEqual(obligation.status,
                         "MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED")
        final=history[-1]["observed"]["service_disposition"]
        self.assertFalse(final["requires_model_recharge_before_return"])
        self.assertFalse(final["battery_return_to_service_proven"])
        self.assertFalse(final["chemical_restoration_proven"])
        return host

    async def test_real_two_manufacturer_finishes_adequate_function(self):
        host=await self.complete_double_finish(1)
        self.assertEqual([e["stage"] for e in
                          host._research_sequence_cursor.research_stage_history],[
            "diagnose","native_main","initial_finish","preload_rest",
            "reviewed_load","before_desulf_review","post_test_model",
            "final_finish","disposition"])

    async def test_real_two_manufacturer_finishes_insufficient_desulf(self):
        host=await self.complete_double_finish(2)
        self.assertEqual([e["stage"] for e in
                          host._research_sequence_cursor.research_stage_history],[
            "diagnose","native_main","initial_finish","preload_rest",
            "reviewed_load","before_desulf_review","reviewed_desulf","rest",
            "post_test_model","final_finish","disposition"])

    async def test_real_two_manufacturer_finishes_unknown_no_desulf(self):
        host=await self.complete_double_finish(3)
        self.assertNotIn("reviewed_desulf",[e["stage"] for e in
                         host._research_sequence_cursor.research_stage_history])

    async def test_preload_manufacturer_finish_proof_must_be_original(self):
        host,_=await self.enter_second_normal(1)
        pinned=self.research.load("nir_load_manufacturer_finish",1)
        history=host._research_sequence_cursor.research_stage_history
        sessions=host._research_sequence_cursor.completed_discharge_sessions
        method_reviews=[m.to_document() for m in host._research_method_reviews]
        def checked(evidence):
            return original_postload_function_recharge_boundary(
                pinned,evidence,sessions,"post_test_model",
                session_id=host._v2_trace_session_id,
                method_reviews=method_reviews)
        self.assertIsNotNone(checked(history))
        for mode in ("watchdog_not_cleared","reused_off_witness",
                     "foreign_finish_session","lost_terminal_off",
                     "finish_was_not_executed","bypass_required_rest",
                     "different_first_finish_stage"):
            tampered=deepcopy(list(history))
            event=next(e for e in tampered if e["stage"]=="initial_finish")
            maker=event["observed"]["model_finish"]
            if mode=="watchdog_not_cleared":
                maker["watchdog_clear_confirmed"]=False
            elif mode=="reused_off_witness":
                maker["terminal_off_witness"]=maker["main_off_witness"]
            elif mode=="foreign_finish_session":
                maker["session_id"]="replayed-older-session"
            elif mode=="lost_terminal_off":
                event["verified_off_reference"]=""
            elif mode=="finish_was_not_executed":
                tampered.remove(event)
            elif mode=="bypass_required_rest":
                tampered=[
                    e for e in tampered if e["stage"]!="preload_rest"]
            else:
                event["stage"]="other_finish"
            with self.subTest(mode=mode):
                self.assertIsNone(checked(tampered))


if __name__=="__main__":
    import unittest
    unittest.main()
