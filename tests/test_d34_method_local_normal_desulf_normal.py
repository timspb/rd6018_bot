"""D34.19 one original D18 START across independently admitted method intents.

The existing physical owner and ORIGINAL review/budget/MAIN ledger are used.
Virtual hardware is NOT a node104 or BW600 acceptance.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from types import SimpleNamespace
import time

from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from battery_registry import record_service_review,latest_service_review
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from runtime.charge.runtime.normal_completion import complete_normal_charge
from application.start_transaction_service import start_profile_transactional_result
from application.charge_session_tick import run_charge_session_tick
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_one_start_original_desulf_budget as desulf
from tests import test_d34_single_start_native_model as native_base
from tests import test_d34_single_start_virtual_owner as base


def normal_desulf_normal_program(version=1,*,analytics=False):
    doc=desulf.composite(version)
    doc["id"]="nir_local_normal_desulf_normal"
    doc["limits"]["max_total_s"]=4000.
    doc["limits"]["max_transitions"]=18
    native=deepcopy(native_base.whole_native(1)["stages"][1])
    second=deepcopy(native)
    second["id"]="post_desulf_main"
    doc["stages"].insert(1,native)
    doc["stages"].insert(3,second)
    if analytics:
        doc["stages"].insert(2,{
            "id":"before_desulf_review","operation":"analysis",
            "working_s":1.,"limits":{"max_s":15.},
        })
        pos=next(i for i,stage in enumerate(doc["stages"])
                 if stage["id"]=="post_desulf_main")
        doc["stages"].insert(pos,{
            "id":"post_desulf_rest","operation":"rest",
            "working_s":2.,"limits":{"max_s":20.},
        })
        doc["stages"].insert(pos+1,{
            "id":"post_desulf_analysis","operation":"analysis",
            "working_s":1.,"limits":{"max_s":15.},
        })
        doc["limits"]["max_transitions"]=25
    return doc


class IndependentNormalDesulfNormal(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await desulf.OriginalDesulfOneStart.asyncSetUp(self)
        native_store=NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts")
        native_store.save("nir_native",1,{
            "schema":1,"base_recipe_id":"native_efb_normal",
            "execution_kind":"native_authority","overrides":{}})
        self.normal_id=await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=975.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=False,
                defect_reference="virtual:no-safety-defect",
                ordinary_charge_needed=True,
                charge_need_reference="independent:service-state"))
        self.research.save(normal_desulf_normal_program(1))
        self.pending.research_program_id="nir_local_normal_desulf_normal"
        self.pending.research_program_version=1
        self.pending.intent=ChargeIntent.NORMAL
        self.wall_base=time.time()
        self.off_patch=patch("application.main_post_off_rest_receipt.SESSION_FILE",
                             str(self.session_file))
        self.off_patch.start()
        self.addCleanup(self.off_patch.stop)

    async def asyncTearDown(self):
        await desulf.OriginalDesulfOneStart.asyncTearDown(self)

    def prepare_original_budget(self,**kwargs):
        return desulf.OriginalDesulfOneStart.prepare_original_budget(self,**kwargs)

    def _elapsed(self,value=None):
        return desulf.OriginalDesulfOneStart._elapsed(self,value)

    def _bounds_for(self,pending):
        return desulf.OriginalDesulfOneStart._bounds_for(self,pending)

    def _monitor(self):
        return desulf.OriginalDesulfOneStart._monitor(self)

    def _observed_off(self,receipt):
        return desulf.OriginalDesulfOneStart._observed_off(self,receipt)

    async def tick(self,t,*,output=False,current=0.,mode=0):
        self.clock=t-100.
        native=base.native_at(t,output=output,current=current,mode=mode)
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(self.wall_base+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,14.7,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=native,is_cc=mode==1)

    async def test_analytical_pre_and_post_desulf_route_reenters_original_main(self):
        self.research.save(normal_desulf_normal_program(2,analytics=True))
        self.pending.research_program_version=2
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        begin=await self.tick(100.,output=False)
        self.assertIn("native_main",begin.get("log_event",""))
        await self.tick(101.,output=False)
        actions={}
        complete_normal_charge(
            host,actions=actions,now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="virtual_original_full_model_method")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:first-model",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        move=await self.tick(113.,output=False)
        self.assertIn("native_main -> before_desulf_review",
                      move.get("log_event",""))
        await self.tick(114.,output=False)
        approved=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> reviewed_desulf",
                      approved.get("log_event",""))
        physical=await self.tick(117.,output=False)
        self.assertNotIn("RESEARCH_STOP",physical.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        await self.tick(120.,output=True,current=.5)
        await self.tick(121.,output=False)
        accepted=await self.tick(122.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_rest",
                      accepted.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        for t in (123.,128.,130.,133.,136.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_desulf_main":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "post_desulf_main")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history[-3:]],[
            "reviewed_desulf","post_desulf_rest","post_desulf_analysis"])
        from runtime.charge.programs.research_postdesulf_main import (
            original_desulf_main_boundary)
        self.assertIsNotNone(original_desulf_main_boundary(
            self.research.load("nir_local_normal_desulf_normal",2),
            history,"post_desulf_main",session_id=sid,
            method_reviews=[m.to_document()
                            for m in host._research_method_reviews]))
        for t in (139.,142.):
            running=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",running.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_desulf_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        self.assertEqual(host._v2_trace_session_id,sid)

    async def test_one_start_complete_original_normal_desulf_normal(self):
        source=await latest_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1")
        self.assertEqual(source.review_id,self.review_id)
        normal=await latest_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default")
        self.assertEqual(normal.review_id,self.normal_id)
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertEqual(len(host._research_method_reviews),3)
        first=await self.tick(100.,output=False)
        self.assertIn("native_main",first.get("log_event",""))
        initial=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical[0][0],"enable")
        original_sid=host._v2_trace_session_id
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        from application.research_program_checkpoint import SESSION_KEY
        from runtime.charge.persistence import read_canonical_session
        doc=read_canonical_session(self.session_file)
        self.assertEqual(len(doc[SESSION_KEY]["method_reviews_v1"]),3)

        original_actions={}
        complete_normal_charge(
            host,actions=original_actions,now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="virtual_original_normal_owner_endpoint")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:original-normal",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        moved=await self.tick(113.,output=False)
        self.assertIn("native_main -> reviewed_desulf",moved.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        entered=await self.tick(114.,output=False)
        self.assertNotIn("RESEARCH_STOP",entered.get("log_event",""))
        self.assertIsNotNone(host._service_review_binding)
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertEqual(host._service_review_binding.intent,"recovery")
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),2)
        progressed=await self.tick(117.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",progressed.get("log_event",""))
        settled=await self.tick(118.,output=False)
        self.assertNotIn("RESEARCH_STOP",settled.get("log_event",""))
        finished_desulf=await self.tick(119.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_main",
                      finished_desulf.get("log_event",""))
        # Original D18 physically completed DESULF; the same canonical
        # event can justify an independent ORIGINAL MAIN segment. The virtual
        # controller has no installed production ratchet, so test the real
        # original guard and its immutable D18 boundary without fabricating
        # a hardware command.
        from dataclasses import replace
        from runtime.charge.strategy.main_current_guard import (
            MainCurrentGuard,GuardError,PendingProposal)
        from runtime.charge.programs.research_main_epoch import (
            independent_main_epoch_evidence)
        before=read_canonical_session(self.session_file)
        ratcheted=replace(MainCurrentGuard.start(
            session_id=original_sid,battery_id="efb-70",
            segment_id=original_sid+":MAIN:initial",
            capacity_ah=70.,recipe_initial_current_a=7.),
            hardware_limit_a=2.,accrued_output_on_s=1800.,
            last_output_on=False,last_stage_main=False)
        successor=ratcheted.next_independent_main(
            segment_id=original_sid+":MAIN:post_desulf_main:1",
            allowed_current_a=7.)
        self.assertLess(ratcheted.hardware_limit_a,
                        successor.hardware_limit_a)
        self.assertEqual(successor.hardware_limit_a,
                         successor.initial_limit_a)
        self.assertEqual(successor.accrued_output_on_s,0.)
        self.assertTrue(independent_main_epoch_evidence(
            before,ratcheted,successor))
        blocked=replace(ratcheted,fault="real_hardware_fault")
        with self.assertRaises(GuardError):
            blocked.next_independent_main(
                segment_id=successor.segment_id,allowed_current_a=7.)
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        from application.recovery_budget_store import read_budget
        ledger_identity=host._research_desulf_completed
        self.assertEqual(ledger_identity["review_id"],self.review_id)
        self.assertEqual(len(ledger_identity["completed_phases"]),1)
        self.assertFalse(ledger_identity["chemical_effect_qualified"])
        transition=await self.tick(120.,output=False)
        self.assertNotIn("RESEARCH_STOP",transition.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        self.assertEqual(host._v2_trace_session_id,original_sid)
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),3)
        # FakeController does not install production MainCurrentGuard;
        # real guarded handoff is separately verified against the actual
        # original canonical D18 journal and MainCurrentGuard model.
        second_guard=getattr(host,"_main_current_guard",None)
        if second_guard is not None:
            self.assertIsNone(second_guard.fault)
            self.assertIsNone(second_guard.pending)
            self.assertEqual(second_guard.session_id,original_sid)
            self.assertTrue(second_guard.segment_id.endswith(
                ":MAIN:post_desulf_main:1"))
            self.assertEqual(second_guard.hardware_limit_a,
                             second_guard.initial_limit_a)
            self.assertEqual(second_guard.accrued_output_on_s,0.)
        completed_actions={}
        complete_normal_charge(
            host,actions=completed_actions,now=self.wall_base+131.,
            voltage=14.7,current=.7,temp=25.,ah=.2,
            reason="virtual_second_original_NORMAL_completion")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:post-desulf-main",
            observed_at_s=self.wall_base+132.,session_file=self.session_file))
        advanced=await self.tick(133.,output=False)
        self.assertIn("post_desulf_main -> rest",advanced.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,original_sid)
        self.assertEqual(host._research_sequence_cursor.research_stage_history[-1][
            "stage"],"post_desulf_main")
        for t in (140.,145.,150.):
            passive=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",passive.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="disposition":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"disposition")
        for t in (155.,175.,180.):
            done=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",done.get("log_event",""))
            if done.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertIn("RESEARCH_PROGRAM_FINISHED",done.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([event["stage"] for event in history],[
            "diagnose","native_main","reviewed_desulf",
            "post_desulf_main","rest","disposition"])
        result=history[-1]["observed"]["service_disposition"]
        self.assertEqual(result["original_verified_treatment_visits"],1)
        self.assertEqual(result["independent_capacity_comparability"],
                         "NOT_ASSESSED")
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertFalse(result["may_start_next_charge"])
        snapshot=read_canonical_session(self.session_file)
        self.assertEqual(snapshot[SESSION_KEY]["session_id"],original_sid)
        self.assertEqual(len(snapshot[SESSION_KEY]["method_reviews_v1"]),3)
        self.assertEqual(self.pending.intent,ChargeIntent.NORMAL)
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),3)



if __name__=="__main__":
    import unittest
    unittest.main()
