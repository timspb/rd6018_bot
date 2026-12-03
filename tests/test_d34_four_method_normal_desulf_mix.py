from __future__ import annotations

"""D34.24 positive original D18 one START across FOUR independent methods.

NORMAL→reviewed DESULF→REST→ANALYSIS→NORMAL→reviewed MIX→REST→D11.
Original physically owned charge/budgeted Step and Native MIX workpoints.
"""
from copy import deepcopy
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from dataclasses import replace
from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,MixObjective,
)
from battery_registry import record_service_review
from tests import test_d34_method_local_normal_desulf_normal as original
from tests import test_d34_one_start_original_mix as mixbase
from tests.test_start_transaction_service import FakeMessage
from application.start_transaction_service import start_profile_transactional_result


def normal_desulf_rest_analysis_normal_mix(version=2):
    doc=original.normal_desulf_normal_program(version,analytics=True)
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=35
    mix_program=mixbase.mixed_program(1)
    native=deepcopy(mix_program["stages"][1])
    mix=deepcopy(mix_program["stages"][2])
    native["id"]="mix_native"
    native["limits"]["max_s"]=30000.
    doc["stages"].insert(-2,native)
    doc["stages"].insert(-2,mix)
    return doc


def normal_desulf_mix_then_final_model(version=3):
    """Fifth independent NORMAL is an explicit published method, not MIX."""
    doc = normal_desulf_rest_analysis_normal_mix(version)
    doc["limits"]["max_total_s"] = 60000.
    doc["limits"]["max_transitions"] = 42
    native = deepcopy(next(s for s in doc["stages"]
                           if s["id"] == "post_desulf_main"))
    native["id"] = "post_mix_final_normal"
    doc["stages"].insert(-1, native)
    return doc


class IndependentNormalDesulfNormalMix(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await original.IndependentNormalDesulfNormal.asyncSetUp(self)
        self.pending.research_program_version=2
        self.mix_objective=MixObjective(
            "EFB","independent:electrolyte-stratification-review",
            True,True,True)
        self.mix_review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            reviewed_at=981.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",
                dangerous_defect=False,
                function_reference="independent:capacity-record",
                history_reference="independent:case-history",
                method_reference="independent:charge-method",
                domain_reference="independent:reviewed-envelope",
                defect_reference="independent:physical-inspection",
                mix_objective=self.mix_objective))
        self.native_library=NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts")
        self.native_library.save("nir_recovery",1,{
            "schema":1,"base_recipe_id":"native_efb_recovery",
            "execution_kind":"native_authority","overrides":{}})
        self.research.save(
            normal_desulf_rest_analysis_normal_mix())

    async def asyncTearDown(self):
        await original.IndependentNormalDesulfNormal.asyncTearDown(self)

    def prepare_original_budget(self,*args,**kwargs):
        return original.IndependentNormalDesulfNormal.prepare_original_budget(
            self,*args,**kwargs)
    def _elapsed(self,*args,**kwargs):
        return original.IndependentNormalDesulfNormal._elapsed(self,*args,**kwargs)
    def _bounds_for(self,*args,**kwargs):
        return original.IndependentNormalDesulfNormal._bounds_for(
            self,*args,**kwargs)
    def _monitor(self,*args,**kwargs):
        return original.IndependentNormalDesulfNormal._monitor(
            self,*args,**kwargs)
    def _observed_off(self,*args,**kwargs):
        return original.IndependentNormalDesulfNormal._observed_off(
            self,*args,**kwargs)
    async def tick(self,t,*,output=False,current=0.,mode=0,mix_voltage=None):
        from unittest.mock import patch
        from application.charge_session_tick import run_charge_session_tick
        from tests import test_d34_single_start_virtual_owner as base
        self.clock=t-100.
        native=base.native_at(t,output=output,current=current,mode=mode)
        voltage=14.7 if mix_voltage is None else float(mix_voltage)
        if mix_voltage is not None:
            native["battery_voltage"]=voltage
            native["voltage"]=voltage
            native["set_voltage_readback_v2"]=voltage
            native["power"]=voltage*float(current)
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(self.wall_base+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,voltage,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=native,is_cc=mode==1)

    async def enter_original_fourth_recovery_native(self):
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        from runtime.charge.runtime.normal_completion import (
            complete_normal_charge,
        )
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        first=await self.tick(100.,output=False)
        self.assertIn("native_main",first.get("log_event",""))
        initial=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        initial_actions={}
        complete_normal_charge(
            host,actions=initial_actions,now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original_first_NORMAL_model_terminal")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:first-original-model",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        move=await self.tick(113.,output=False)
        self.assertIn("native_main -> before_desulf_review",
                      move.get("log_event",""))
        before=await self.tick(114.,output=False)
        self.assertNotIn("RESEARCH_STOP",before.get("log_event",""))
        choice=await self.tick(116.,output=False)
        self.assertIn("before_desulf_review -> reviewed_desulf",
                      choice.get("log_event",""))
        starting=await self.tick(117.,output=False)
        self.assertNotIn("RESEARCH_STOP",starting.get("log_event",""))
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        on=await self.tick(120.,output=True,current=.5)
        self.assertNotIn("RESEARCH_STOP",on.get("log_event",""))
        off=await self.tick(121.,output=False)
        self.assertNotIn("RESEARCH_STOP",off.get("log_event",""))
        retired=await self.tick(122.,output=False)
        self.assertIn("reviewed_desulf -> post_desulf_rest",
                      retired.get("log_event",""))
        self.assertIsNone(host._service_review_binding)
        for t in (123.,128.,130.,133.,136.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference==(
                    "post_desulf_main"):
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "post_desulf_main")
        second=await self.tick(139.,output=False)
        self.assertNotIn("RESEARCH_STOP",second.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_desulf_main")
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        actions={}
        complete_normal_charge(
            host,actions=actions,now=self.wall_base+149.,
            voltage=14.7,current=.7,temp=25.,ah=.18,
            reason="original_second_NORMAL_model_terminal")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:second-original-model",
            observed_at_s=self.wall_base+150.,session_file=self.session_file))
        next_step=await self.tick(152.,output=False)
        self.assertIn("post_desulf_main -> mix_native",
                      next_step.get("log_event",""))
        entry=await self.tick(153.,output=False)
        self.assertNotIn("RESEARCH_STOP",entry.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "mix_native")
        self.assertEqual(host._v2_intent,ChargeIntent.RECOVERY)
        self.assertEqual(host._service_review_binding.review_id,
                         self.mix_review_id)
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_recovery")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","before_desulf_review",
            "reviewed_desulf","post_desulf_rest","post_desulf_analysis",
            "post_desulf_main"])
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"],"normal")
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]), 5 if self.pending.research_program_version==3 else 4)
        return host

    async def test_normal_desulf_rest_analysis_normal_to_recovery_native(self):
        host=await self.enter_original_fourth_recovery_native()
        self.assertEqual(host._v2_intent,ChargeIntent.RECOVERY)

    async def test_full_original_normal_desulf_rest_analysis_normal_mix_d11(self):
        from types import SimpleNamespace
        from tests.test_charge_controller_authority import (
            FixedRuntime,analysis_at,
        )
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from mix_active_authority import MixActiveTimeAuthority
        from application.controller_action_execution import (
            execute_controller_action_batch,
        )
        import logging,time
        host=await self.enter_original_fourth_recovery_native()
        original_sid=host._v2_trace_session_id
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"four-original-methods-mix-clock.json",
            monotonic=lambda:time.monotonic(),
            wall_time=lambda:time.time())
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(
            analysis_at(14000.,voltage=14.7,current=.2,current_min=.2,
                        seconds_since_min=3*3600.))
        first=await self.tick(180.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",first.get("log_event",""))
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        second=await self.tick(210.,output=True,current=.2)
        self.assertEqual(host.current_stage,host.STAGE_MIX)
        self.assertIn("MIX_STARTED",second.get("log_event",""))
        self.assertEqual(
            host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference,
            "mix_native")
        mix_voltage=float(host._v2_target_voltage_v)
        stale=await self.tick(220.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",stale.get("log_event",""))
        self.assertIsNone(host._research_mix_live_proof)
        physically_set=await self.app.execution_port.apply_intent(
            SimpleNamespace(requested_voltage_v=mix_voltage))
        self.assertTrue(physically_set.verified)
        live=await self.tick(
            225.,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertNotIn("RESEARCH_STOP",live.get("log_event",""))
        self.assertEqual(host._research_mix_live_proof["native_stage_id"],
                         "mix_native")
        first_finish=self.wall_base+230.
        host._v2_runtime=FixedRuntime(
            analysis_at(first_finish,voltage=mix_voltage,current=.2,
                        current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        holding=await self.tick(
            230.,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertEqual(host.current_stage,host.STAGE_MIX,holding)
        self.assertIn("V2_FINISH_HOLD_START",holding.get("log_event",""))
        deadline=230.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+deadline,voltage=mix_voltage,
                        current=.2,current_min=.2,seconds_since_min=7200.))
        off_action=await self.tick(
            deadline,output=True,current=.2,mix_voltage=mix_voltage)
        self.assertEqual(host.current_stage,host.STAGE_SAFE_WAIT,off_action)
        self.assertTrue(off_action["mix_final_off_proof_required"])
        port=self.app.execution_port
        async def original_physical_off(actions,live,**kwargs):
            receipt=await port.disable(
                SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False,final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=receipt.verified,
                mix_final_off_evidence_id=receipt.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions=original_physical_off
        logs=[]
        await execute_controller_action_batch(
            off_action,mixbase.base.native_at(
                deadline,output=True,current=.2),
            execution_port=port,controller=host,
            battery_v=mix_voltage,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:logs.append(a),
            logger=logging.getLogger("test:four-reviewed-methods"))
        self.assertIsNotNone(host._research_mix_completed)
        self.assertEqual(host._research_mix_completed.native_stage_id,
                         "mix_native")
        self.assertEqual(port.physical[-1][0],"off")
        advanced=await self.tick(deadline+5.,output=False)
        self.assertIn("mix_native -> reviewed_mix",
                      advanced.get("log_event",""))
        confirmed=await self.tick(deadline+6.,output=False)
        self.assertIn("reviewed_mix -> rest",
                      confirmed.get("log_event",""))
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_trace_session_id,original_sid)
        for t in (deadline+11.,deadline+16.,deadline+21.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if outcome.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertEqual(outcome.get("log_event"),
                         "RESEARCH_PROGRAM_FINISHED")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","before_desulf_review",
            "reviewed_desulf","post_desulf_rest","post_desulf_analysis",
            "post_desulf_main","mix_native","reviewed_mix",
            "rest","disposition"])
        result=history[-1]["observed"]["service_disposition"]
        self.assertEqual(result["original_verified_treatment_visits"],2)
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertFalse(result["may_start_next_charge"])
        self.assertEqual([x[0] for x in port.physical].count(
            "enable"),4)
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],original_sid)
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]),4)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"],"normal")

    async def test_original_postmix_full_model_recharge_one_start(self):
        """Actual Native MIX physical OFF -> REST -> independent NORMAL -> D11."""
        from types import SimpleNamespace
        from tests.test_charge_controller_authority import FixedRuntime, analysis_at
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from mix_active_authority import MixActiveTimeAuthority
        from application.controller_action_execution import execute_controller_action_batch
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        import logging, time

        self.research.save(normal_desulf_mix_then_final_model())
        self.pending.research_program_version = 3
        host = await self.enter_original_fourth_recovery_native()
        sid = host._v2_trace_session_id
        port = self.app.execution_port
        host._mix_active_authority = MixActiveTimeAuthority(
            path=Path(self.root.name) / "post-mix-final-model-clock.json",
            monotonic=time.monotonic, wall_time=time.time)
        host._v2_target_voltage_v = 14.7
        host.stage_start_time = 1000.
        host.total_start_time = 1000.
        host._last_known_output_on = True
        host._v2_runtime = FixedRuntime(
            analysis_at(14000., voltage=14.7, current=.2,
                        current_min=.2, seconds_since_min=10800.))
        await self.tick(180., output=True, current=.2)
        start = await self.tick(210., output=True, current=.2)
        self.assertIn("MIX_STARTED", start.get("log_event", ""))
        mix_voltage = float(host._v2_target_voltage_v)
        receipt = await port.apply_intent(
            SimpleNamespace(requested_voltage_v=mix_voltage))
        self.assertTrue(receipt.verified)
        await self.tick(225., output=True, current=.2, mix_voltage=mix_voltage)
        self.assertIsNotNone(host._research_mix_live_proof)
        host._v2_runtime = FixedRuntime(
            analysis_at(self.wall_base+230., voltage=mix_voltage,
                        current=.2, current_min=.2, seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        await self.tick(230., output=True, current=.2,
                        mix_voltage=mix_voltage)
        deadline = 230. + mix_finish_hold_seconds() + 1.
        host._v2_runtime = FixedRuntime(
            analysis_at(self.wall_base+deadline, voltage=mix_voltage,
                        current=.2, current_min=.2, seconds_since_min=7200.))
        off_action = await self.tick(deadline, output=True, current=.2,
                                     mix_voltage=mix_voltage)
        self.assertTrue(off_action["mix_final_off_proof_required"])

        async def physical_off(actions, live, **kwargs):
            result = await port.disable(
                SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False, final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=result.verified,
                mix_final_off_evidence_id=result.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions = physical_off
        await execute_controller_action_batch(
            off_action, mixbase.base.native_at(
                deadline, output=True, current=.2),
            execution_port=port, controller=host,
            battery_v=mix_voltage, current=.2, temp=25., ah=1.,
            max_stage_current_a=8., recipe_voltage_ceiling_v=17.5,
            notify=lambda *a, **kw: None,
            log_event=lambda *a: None,
            logger=logging.getLogger("test:postmix-final-model"))
        self.assertIsNotNone(host._research_mix_completed)
        retired = await self.tick(deadline + 5., output=False)
        self.assertIn("mix_native -> reviewed_mix",
                      retired.get("log_event", ""))
        reviewed = await self.tick(deadline + 6., output=False)
        self.assertIn("reviewed_mix -> rest",
                      reviewed.get("log_event", ""))
        self.assertEqual(host._v2_intent, ChargeIntent.NORMAL)
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_trace_session_id, sid)

        for t in (deadline+11., deadline+16., deadline+21.):
            outcome = await self.tick(t, output=False)
            self.assertNotIn("RESEARCH_STOP", outcome.get("log_event", ""))
            stage = host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference
            if stage == "post_mix_final_normal":
                break
        self.assertEqual(stage, "post_mix_final_normal")
        final = await self.tick(t+1., output=False)
        self.assertNotIn("RESEARCH_STOP", final.get("log_event", ""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_mix_final_normal")
        self.assertEqual(host._v2_trace_session_id, sid)
        self.assertEqual(host._v2_intent, ChargeIntent.NORMAL)
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_normal")
        from unittest.mock import patch
        # The synthetic MIX hold advances virtual wall time by hours.
        # The original terminal writer must see the same clock as its CAS.
        with patch("time.time", return_value=self.wall_base+t+12.):
            complete_normal_charge(
                host, actions={}, now=self.wall_base+t+12.,
                voltage=14.7, current=.7, temp=25., ah=.24,
                reason="post_original_MIX_independent_model_charge")
        await port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host, witness="execution-port-off:post-mix-final-model",
            observed_at_s=self.wall_base+t+13.,
            session_file=self.session_file))
        ended = await self.tick(t+14., output=False)
        self.assertIn("post_mix_final_normal -> disposition",
                      ended.get("log_event", ""))
        finished = await self.tick(t+15., output=False)
        self.assertEqual(finished.get("log_event"),
                         "RESEARCH_PROGRAM_FINISHED")
        history = host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history][-5:],
                         ["mix_native", "reviewed_mix", "rest",
                          "post_mix_final_normal", "disposition"])
        self.assertEqual(host._v2_trace_session_id, sid)
        from runtime.charge.persistence import read_canonical_session
        raw = read_canonical_session(self.session_file)
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]), 5)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"], "normal")
        result = history[-1]["observed"]["service_disposition"]
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertFalse(result["may_start_next_charge"])
        # Exercise the exact physical D18 source independently of the live
        # handoff. A forged MIX completion or passive visit cannot re-enable.
        from runtime.charge.programs.research_postmix_main import (
            original_postmix_main_boundary,
        )
        canonical = raw["research_composite_session_v1"]
        prefinal = history[:-2]
        reviews = canonical["method_reviews_v1"]
        program = canonical["program_snapshot"]
        def source(events, source_reviews=reviews):
            return original_postmix_main_boundary(
                program, events, "post_mix_final_normal",
                session_id=sid, method_reviews=source_reviews)
        self.assertIsNotNone(source(prefinal))
        no_off = deepcopy(prefinal)
        next(e for e in no_off if e["stage"]=="reviewed_mix")[
            "observed"]["model_mix"]["independent_mix_off_witness"] = ""
        self.assertIsNone(source(no_off))
        wrong_session = deepcopy(prefinal)
        next(e for e in wrong_session if e["stage"]=="reviewed_mix")[
            "observed"]["model_mix"]["session_id"] = "alien-session"
        self.assertIsNone(source(wrong_session))
        no_rest = deepcopy(prefinal)
        next(e for e in no_rest if e["stage"]=="rest")[
            "observed"]["last_qualified_measurement"] = None
        self.assertIsNone(source(no_rest))
        bad_review = deepcopy(reviews)
        next(r for r in bad_review if r["stage_id"]=="post_mix_final_normal")[
            "intent"] = "recovery"
        self.assertIsNone(source(prefinal, bad_review))
        bad_graph = deepcopy(prefinal)
        bad_graph[-1]["next_stage"] = "unreviewed_stage"
        self.assertIsNone(source(bad_graph))

    async def test_original_four_method_review_sources_one_start(self):
        document=self.research.load(
            "nir_local_normal_desulf_normal",2)
        from application.research_mix_existing_owner import reviewed_mix_pair
        from application.research_desulf_existing_owner import reviewed_desulf_stage
        self.assertEqual(reviewed_desulf_stage(document)["id"],"reviewed_desulf")
        pair=reviewed_mix_pair(document)
        self.assertEqual((pair[0]["id"],pair[1]["id"]),
                         ("mix_native","reviewed_mix"))
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        self.assertEqual([x.stage_id for x in host._research_method_reviews],[
            "native_main","reviewed_desulf","post_desulf_main","mix_native"])
        self.assertEqual([x.intent for x in host._research_method_reviews],[
            "normal","recovery","normal","recovery"])
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]),4)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"],"normal")
        self.assertEqual(self.app.execution_port.physical,[])


if __name__=="__main__":
    import unittest
    unittest.main()
