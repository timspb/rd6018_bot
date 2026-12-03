"""D34.27: original model FINISH after independently reviewed MIX, one D18 START.

Hardware is virtual. All manufacturer FINISH actions use the existing D08
recipe/edge watchdog/physical OFF owner; MIX uses the existing Native owner.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import logging
import time

from pb_domain import ChargeIntent
from battery_registry import record_service_review
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, MixObjective, ServiceReviewEvidence,
)
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from application.start_transaction_service import start_profile_transactional_result
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_method_local_finish_desulf_finish as base
from tests import test_d34_one_start_original_mix as mixbase


def program(version=2):
    doc=base.model_recovery_model()
    doc["version"]=version
    doc["limits"]["max_total_s"]=66000.
    doc["limits"]["max_transitions"]=45
    mix_program=mixbase.mixed_program(1)
    mix_native=deepcopy(mix_program["stages"][1])
    mix=deepcopy(mix_program["stages"][2])
    mix_native["id"]="mix_native"
    mix_native["limits"]["max_s"]=30000.
    finish_idx=next(i for i,s in enumerate(doc["stages"])
                    if s["id"]=="post_desulf_finish")
    doc["stages"][finish_idx+1:finish_idx+1]=[mix_native,mix]
    final_native=deepcopy(next(s for s in doc["stages"]
                               if s["id"]=="post_desulf_main"))
    final_native["id"]="post_mix_final_normal"
    final_finish=deepcopy(next(s for s in doc["stages"]
                               if s["id"]=="post_desulf_finish"))
    final_finish["id"]="post_mix_final_finish"
    rest_idx=next(i for i,s in enumerate(doc["stages"]) if s["id"]=="rest")
    doc["stages"][rest_idx+1:rest_idx+1]=[final_native,final_finish]
    return doc


class PostMixManufacturerFinish(base.ManufacturerFinishDesulfManufacturerFinish):
    # The base test fixes a two-NORMAL route; this subclass publishes a
    # different three-NORMAL programme and exercises its own full scenario.
    test_real_model_finish_desulf_model_finish_same_original_start = None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.mix_objective=MixObjective(
            "EFB","independent:electrolyte-stratification-review",
            True,True,True)
        self.mix_review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            reviewed_at=990.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",
                dangerous_defect=False,
                function_reference="independent:capacity-record",
                history_reference="independent:case-history",
                method_reference="independent:charge-method",
                domain_reference="independent:reviewed-envelope",
                defect_reference="independent:physical-inspection",
                mix_objective=self.mix_objective))
        NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts").save(
            "nir_recovery",1,{
                "schema":1,"base_recipe_id":"native_efb_recovery",
                "execution_kind":"native_authority","overrides":{}})
        self.research.save(program())
        self.pending.research_program_version=2

    async def to_physical_desulf(self):
        """First accepted original NORMAL/FINISH, then DESULF entry."""
        from application.main_finish_continuation import (
            request_main_finish_off, commit_verified_main_off_to_finish,
        )
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        self.assertEqual(len(host._research_method_reviews),5)
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+105.,
            voltage=14.,current=.2,ah=.1))
        first_off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=first_off.native_off_witness_reference,
            observed_at_s=self.wall_base+106.)
        await self.finish_tick(110.,output=False)
        for t in (120.,180.,240.,300.,360.,420.):
            outcome=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(422.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        main=await self.finish_tick(425.,output=False)
        self.assertIn("native_main -> reviewed_finish",main.get("log_event",""))
        finished=await self.finish_tick(430.,output=False)
        self.assertIn("reviewed_finish -> reviewed_desulf",
                      finished.get("log_event",""))
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        return host

    async def enter_native_mix_after_two_verified_finishes(self):
        """Actual original D08 MAIN/FINISH twice, with DESULF between."""
        from application.main_finish_continuation import (
            request_main_finish_off, commit_verified_main_off_to_finish,
        )
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        host=await self.to_physical_desulf()
        for stamp, output, current in (
                (435., False, 0.), (439., True, .5),
                (440., False, 0.), (441., False, 0.)):
            reply=await self.finish_tick(stamp,output=output,current=current)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
        self.assertIn("reviewed_desulf -> post_desulf_main",
                      reply.get("log_event",""))
        prepared=await self.finish_tick(442.,output=False)
        self.assertNotIn("RESEARCH_STOP",prepared.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+450.,
            voltage=14.,current=.2,ah=.15))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+451.)
        pending=await self.finish_tick(455.,output=False)
        self.assertNotIn("RESEARCH_STOP",pending.get("log_event",""))
        for t in (465.,525.,585.,645.,705.,765.):
            ongoing=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(767.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "post_desulf_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        step=await self.finish_tick(770.,output=False)
        self.assertIn("post_desulf_main -> post_desulf_finish",
                      step.get("log_event",""))
        step=await self.finish_tick(775.,output=False)
        self.assertIn("post_desulf_finish -> mix_native",
                      step.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])
        # The previous physically completed FINISH must be retired before
        # opening a DIFFERENT, independently reviewed Recovery/MIX method.
        stage=await self.finish_tick(780.,output=False)
        self.assertNotIn("RESEARCH_STOP",stage.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "mix_native")
        self.assertEqual(host._v2_intent,ChargeIntent.RECOVERY)
        self.assertEqual(host._service_review_binding.review_id,self.mix_review_id)
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertIsNone(host._research_model_finish_plan)
        self.assertEqual(host._v2_trace_session_id,
                         host._research_session_id)
        return host

    async def mix_tick(self,t,*,output=False,current=0.,mix_voltage=None):
        """One original D18 tick, with native workpoint readback for MIX."""
        from application.charge_session_tick import run_charge_session_tick
        from tests import test_d34_single_start_virtual_owner as virtual
        report=virtual.native_at(t,output=output,current=current)
        voltage=14.7 if mix_voltage is None else float(mix_voltage)
        if mix_voltage is not None:
            report["battery_voltage"]=voltage
            report["voltage"]=voltage
            report["set_voltage_readback_v2"]=voltage
            report["power"]=voltage*float(current)
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(self.wall_base+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,voltage,float(current),25.,True,
                float(t)/3600,bool(output),native_live=report,is_cc=False)

    async def enter_postmix_final_model(self):
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from mix_active_authority import MixActiveTimeAuthority
        from application.controller_action_execution import execute_controller_action_batch
        from tests import test_d34_single_start_virtual_owner as virtual

        host=await self.enter_native_mix_after_two_verified_finishes()
        port=self.app.execution_port
        sid=host._v2_trace_session_id
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"final-reviewed-mix-clock.json",
            monotonic=time.monotonic,wall_time=time.time)
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(
            analysis_at(14000.,voltage=14.7,current=.2,current_min=.2,
                        seconds_since_min=10800.))
        first=await self.mix_tick(805.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",first.get("log_event",""))
        start=await self.mix_tick(835.,output=True,current=.2)
        self.assertIn("MIX_STARTED",start.get("log_event",""))
        mix_voltage=float(host._v2_target_voltage_v)
        receipt=await port.apply_intent(
            SimpleNamespace(requested_voltage_v=mix_voltage))
        self.assertTrue(receipt.verified)
        fresh=await self.mix_tick(
            840.,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertNotIn("RESEARCH_STOP",fresh.get("log_event",""))
        self.assertIsNotNone(host._research_mix_live_proof)
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+850.,voltage=mix_voltage,
                        current=.2,current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        hold=await self.mix_tick(
            850.,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertIn("V2_FINISH_HOLD_START",hold.get("log_event",""))
        deadline=850.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+deadline,voltage=mix_voltage,
                        current=.2,current_min=.2,seconds_since_min=7200.))
        off_action=await self.mix_tick(
            deadline,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertTrue(off_action["mix_final_off_proof_required"])
        async def original_physical_off(actions,live,**kwargs):
            result=await port.disable(
                SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False,final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=result.verified,
                mix_final_off_evidence_id=result.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions=original_physical_off
        await execute_controller_action_batch(
            off_action,virtual.native_at(deadline,output=True,current=.2),
            execution_port=port,controller=host,
            battery_v=mix_voltage,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:None,
            logger=logging.getLogger("test:postmix-third-manufacturer-finish"))
        self.assertIsNotNone(host._research_mix_completed)
        retired=await self.mix_tick(deadline+5.,output=False)
        self.assertIn("mix_native -> reviewed_mix",
                      retired.get("log_event",""))
        reviewed=await self.mix_tick(deadline+6.,output=False)
        self.assertIn("reviewed_mix -> rest",
                      reviewed.get("log_event",""))
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertIsNone(host._service_review_binding)
        final_step=None
        for t in (deadline+11.,deadline+16.,deadline+21.):
            outcome=await self.mix_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            final_step=host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference
            if final_step=="post_mix_final_normal":
                break
        self.assertEqual(final_step,"post_mix_final_normal")
        started=await self.finish_tick(t+1.,output=False)
        self.assertNotIn("RESEARCH_STOP",started.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_mix_final_normal")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertEqual(host._research_model_finish_plan,
                         host._research_finish_visit_plans.for_native(
                             "post_mix_final_normal"))
        self.assertIsNone(host._research_finish_completion)
        self.assertIsNone(host._step_recipe_session_identity)
        return host,t+1.

    async def test_positive_postmix_third_manufacturer_finish_to_d11(self):
        from application.main_finish_continuation import (
            request_main_finish_off,commit_verified_main_off_to_finish,
        )
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        host,now=await self.enter_postmix_final_model()
        port=self.app.execution_port
        sid=host._v2_trace_session_id
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+now+5.,
            voltage=14.,current=.2,ah=.25))
        off=await port.disable(SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=port,main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+now+6.)
        reply=await self.finish_tick(now+10.,output=False)
        self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
        for t in (now+20.,now+80.,now+140.,now+200.,now+260.,now+320.):
            reply=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(now+322.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        finish=host._research_finish_completion
        self.assertEqual(finish.native_stage_id,"post_mix_final_normal")
        self.assertEqual(finish.finish_stage_id,"post_mix_final_finish")
        self.assertTrue(finish.watchdog_clear_confirmed)
        main=await self.finish_tick(now+325.,output=False)
        self.assertIn("post_mix_final_normal -> post_mix_final_finish",
                      main.get("log_event",""))
        seen=await self.finish_tick(now+330.,output=False)
        self.assertIn("post_mix_final_finish -> disposition",
                      seen.get("log_event",""))
        completed=await self.finish_tick(now+335.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      completed.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear","arm","clear"])
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","reviewed_finish","reviewed_desulf",
            "post_desulf_main","post_desulf_finish","mix_native",
            "reviewed_mix","rest","post_mix_final_normal",
            "post_mix_final_finish","disposition"])
        finishes=[e["observed"]["model_finish"] for e in history
                  if e["stage"] in (
                      "reviewed_finish","post_desulf_finish",
                      "post_mix_final_finish")]
        self.assertEqual(len(finishes),3)
        self.assertEqual(len({f["terminal_off_witness"] for f in finishes}),3)
        self.assertEqual(len({f["endpoint_off_witness"] for f in finishes}),3)
        self.assertTrue(all(f["session_id"]==sid for f in finishes))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["chemical_restoration_proven"])

    async def test_original_mixed_method_denies_forged_finish_and_off(self):
        from runtime.charge.programs.research_normal_mix_boundary import (
            original_normal_mix_boundary,
        )
        host=await self.enter_native_mix_after_two_verified_finishes()
        doc=self.research.load("nir_model_recovery_model",2)
        original=list(host._research_sequence_cursor.research_stage_history)
        reviews=[m.to_document() for m in host._research_method_reviews]
        def checked(history):
            return original_normal_mix_boundary(
                doc,history,"mix_native",reviews=reviews)
        self.assertIsNotNone(checked(original))
        broken=deepcopy(original)
        finish=next(e for e in broken
                    if e["stage"]=="post_desulf_finish")
        finish["observed"]["model_finish"]["watchdog_clear_confirmed"]=False
        self.assertIsNone(checked(broken))
        broken=deepcopy(original)
        finish=next(e for e in broken
                    if e["stage"]=="post_desulf_finish")
        finish["observed"]["model_finish"]["terminal_off_witness"]="forged"
        self.assertIsNone(checked(broken))
        broken=deepcopy(original)
        finish=next(e for e in broken
                    if e["stage"]=="post_desulf_finish")
        finish["verified_off_reference"]="execution-port-off:unrelated"
        self.assertIsNone(checked(broken))
        broken=deepcopy(original)
        native=next(e for e in broken
                    if e["stage"]=="post_desulf_main")
        native["observed"]["native_model_terminal"]=None
        self.assertIsNone(checked(broken))
        broken=deepcopy(original)
        broken[-1]["next_stage"]="unreviewed_owner"
        self.assertIsNone(checked(broken))

    async def test_real_two_model_finishes_enter_independent_mix(self):
        host=await self.enter_native_mix_after_two_verified_finishes()
        self.assertEqual([s["stage"] for s in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","reviewed_finish",
                          "reviewed_desulf","post_desulf_main",
                          "post_desulf_finish"])
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])

    async def test_pinned_three_model_finish_visits_and_independent_mix(self):
        from application.research_finish_existing_owner import (
            reviewed_finish_pairs,
        )
        from application.research_mix_existing_owner import reviewed_mix_pair
        doc=self.research.load("nir_model_recovery_model",2)
        self.assertEqual([x[0]["id"] for x in reviewed_finish_pairs(doc)],
                         ["native_main","post_desulf_main",
                          "post_mix_final_normal"])
        self.assertEqual(reviewed_mix_pair(doc)[0]["id"],"mix_native")
        result=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(result.started,result)
        host=self.app.charge_controller
        self.assertEqual([r.stage_id for r in host._research_method_reviews],
                         ["native_main","reviewed_desulf",
                          "post_desulf_main","mix_native",
                          "post_mix_final_normal"])
        self.assertEqual(len(host._research_finish_visit_plans.by_native_id),3)
        self.assertEqual(self.app.execution_port.physical,[])


if __name__=="__main__":
    import unittest
    unittest.main()
