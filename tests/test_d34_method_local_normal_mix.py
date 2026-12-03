from __future__ import annotations

"""D34.23 positive original ONE START from model NORMAL into reviewed Native MIX.

Real virtual original Native owner and original independent registry MIX
purpose, not a second high-voltage actuator or synthetic MIX completion.
"""

from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from tests import test_d34_one_start_original_mix as mixbase
from tests import test_d34_single_start_native_model as nativebase
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from battery_registry import record_service_review
from tests.test_start_transaction_service import FakeMessage
from application.start_transaction_service import start_profile_transactional_result


def reviewed_normal_then_mix(*,version=1,analytical=False):
    document=mixbase.mixed_program(version)
    document["id"]="nir_normal_then_mix"
    document["limits"]["max_total_s"]=40000.
    normal=deepcopy(nativebase.whole_native(1)["stages"][1])
    normal["id"]="normal_main"
    document["stages"][1]["id"]="mix_native"
    document["stages"].insert(1,normal)
    if analytical:
        document["stages"].insert(2,{
            "id":"service_analysis","operation":"analysis",
            "working_s":1.,"limits":{"max_s":15.},
            "transitions":[
                {"to":"mix_native",
                 "when":{"stage":"normal_main","status":"COMPLETED"}},
                {"to":"disposition"}],
        })
    return document


class OriginalNormalThenMix(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await mixbase.ExistingModelMixInOriginalOneStart.asyncSetUp(self)
        self.pending.intent=ChargeIntent.NORMAL
        self.normal_review=await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=975.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=False,
                defect_reference="independent:pre-treatment-inspection"))
        self.research.save(reviewed_normal_then_mix())
        self.pending.research_program_id="nir_normal_then_mix"
        self.pending.research_program_version=1

    async def asyncTearDown(self):
        await mixbase.ExistingModelMixInOriginalOneStart.asyncTearDown(self)

    async def tick(self,*args,**kwargs):
        return await mixbase.ExistingModelMixInOriginalOneStart.tick(self,*args,**kwargs)

    async def enter_original_mix_native(
            self,*,method_intent=ChargeIntent.RECOVERY):
        document=self.research.load(
            "nir_normal_then_mix",self.pending.research_program_version)
        from application.research_mix_existing_owner import reviewed_mix_pair
        first,second=reviewed_mix_pair(document)
        self.assertEqual((first["id"],second["id"]),
                         ("mix_native","reviewed_mix"))
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertEqual([m.stage_id for m in host._research_method_reviews],
                         ["normal_main","mix_native"])
        self.assertEqual([m.intent for m in host._research_method_reviews],
                         ["normal",method_intent.value])
        self.assertEqual(host._v2_trace_session_id,host._research_session_id)
        self.assertEqual(self.app.execution_port.physical,[])
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        first=await self.tick(100.,output=False)
        self.assertIn("normal_main",first.get("log_event",""))
        initial=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        self.assertEqual(
            host._native_recipe_session_selection.base_recipe_id,
            "native_efb_normal")
        from runtime.charge.runtime.normal_completion import (
            complete_normal_charge,
        )
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        import time
        original_actions={}
        complete_normal_charge(
            host,actions=original_actions,now=self.wall_base+120.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="virtual_original_normal_model_endpoint")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:original-normal",
            observed_at_s=self.wall_base+121.,
            session_file=self.session_file))
        move=await self.tick(122.,output=False)
        analytical=any(stage["id"]=="service_analysis"
                       for stage in document["stages"])
        self.assertIn("normal_main -> "+(
            "service_analysis" if analytical else "mix_native"),
            move.get("log_event",""))
        self.assertEqual(host.current_stage,host.STAGE_PREP)
        self.assertEqual(host._v2_trace_session_id,
                         host._research_session_id)
        if analytical:
            passive=await self.tick(123.,output=False)
            self.assertNotIn("RESEARCH_STOP",passive.get("log_event",""))
            chosen=await self.tick(125.,output=False)
            self.assertIn("service_analysis -> mix_native",
                          chosen.get("log_event",""))
            history=host._research_sequence_cursor.research_stage_history
            self.assertEqual(history[-1]["stage"],"service_analysis")
            self.assertEqual(
                history[-1]["condition_evaluations"][0]["status"],"MATCH")
        from runtime.charge.persistence import read_canonical_session
        from unittest.mock import patch
        original_enable=self.app.execution_port.enable
        original_save=host._save_session
        def audited_original_save(*args,**kwargs):
            result=original_save(*args,**kwargs)
            durable=read_canonical_session(self.session_file)
            if (durable.get("v2_intent")==method_intent.value
                    and durable.get("stage")==host.STAGE_PREP
                    and durable.get("research_composite_session_v1",{}).get(
                        "current_stage")=="mix_native"):
                self.recovery_preparation_off_checkpoint=durable
            return result
        async def original_audited_enable(*args,**kwargs):
            # The physical-equivalent original port must only issue ON
            # after stage-specific method review is already durable.
            self.recovery_pre_enable=read_canonical_session(
                self.session_file)
            return await original_enable(*args,**kwargs)
        with patch.object(host,"_save_session",
                          side_effect=audited_original_save),patch.object(
                self.app.execution_port,"enable",
                side_effect=original_audited_enable):
            enable_recovery=await self.tick(
                126. if analytical else 123.,output=False)
        self.assertNotIn("RESEARCH_STOP",enable_recovery.get("log_event",""))
        self.assertEqual(self.recovery_preparation_off_checkpoint["stage"],
                         host.STAGE_PREP)
        self.assertEqual(self.recovery_pre_enable["v2_intent"],
                         method_intent.value)
        self.assertEqual(self.recovery_preparation_off_checkpoint[
            "research_composite_session_v1"]["outer_start_intent"],"normal")
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_"+method_intent.value)
        expected_review=(
            self.review_id if method_intent is ChargeIntent.RECOVERY
            else self.conditioning_review_id)
        self.assertEqual(host._service_review_binding.review_id,expected_review)
        self.assertEqual(host._v2_trace_session_id,
                         host._research_session_id)
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),2)
        return host

    async def test_real_start_admits_independently_reviewed_normal_then_mix(self):
        host=await self.enter_original_mix_native()
        self.assertEqual(host._v2_intent,ChargeIntent.RECOVERY)
        self.assertEqual(
            host._native_recipe_session_selection.intent,"recovery")
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],
                         host._research_session_id)
        self.assertEqual(raw["service_review_v1"]["review_id"],self.review_id)
        self.assertEqual(len(raw["research_composite_session_v1"][
            "method_reviews_v1"]),2)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"],"normal")
        self.assertEqual(raw["v2_intent"],"recovery")
        from dataclasses import replace
        from runtime.charge.strategy.main_current_guard import MainCurrentGuard
        from runtime.charge.programs.research_normal_mix_boundary import (
            independent_normal_mix_main_epoch,
        )
        guard=replace(MainCurrentGuard.start(
            session_id=host._v2_trace_session_id,battery_id="efb-70",
            segment_id=host._v2_trace_session_id+":MAIN:normal_main:1",
            capacity_ah=70.,recipe_initial_current_a=7.),
            hardware_limit_a=2.,accrued_output_on_s=1800.,
            last_output_on=False,last_stage_main=False)
        successor=guard.next_independent_main(
            segment_id=host._v2_trace_session_id+":MAIN:mix_native:1",
            allowed_current_a=7.)
        self.assertTrue(independent_normal_mix_main_epoch(
            self.recovery_preparation_off_checkpoint,guard,successor))
        self.assertEqual(successor.hardware_limit_a,
                         successor.initial_limit_a)
        self.assertEqual(successor.proposal_sequence,
                         guard.proposal_sequence)

    async def complete_original_normal_to_mix(
            self,*,method_intent=ChargeIntent.RECOVERY):
        host=await self.enter_original_mix_native(
            method_intent=method_intent)
        from pathlib import Path
        from types import SimpleNamespace
        from tests.test_charge_controller_authority import (
            FixedRuntime,analysis_at,
        )
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from application.controller_action_execution import (
            execute_controller_action_batch,
        )
        from mix_active_authority import MixActiveTimeAuthority
        import time,logging
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        outer_session=host._v2_trace_session_id
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"mixed-original-clock.json",
            monotonic=lambda:time.monotonic(),
            wall_time=lambda:time.time())
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(
            analysis_at(14000.,voltage=14.7,current=.2,current_min=.2,
                        seconds_since_min=3*3600.))
        first=await self.tick(130.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",first.get("log_event",""))
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        second=await self.tick(160.,output=True,current=.2)
        self.assertEqual(host.current_stage,host.STAGE_MIX)
        self.assertIn("MIX_STARTED",second.get("log_event",""))
        mix_position=next(
            i for i,step in enumerate(
                host._research_sequence_cursor.plan.steps)
            if step.reference=="mix_native")
        self.assertEqual(host._research_sequence_cursor.position,
                         mix_position)
        voltage=float(host._v2_target_voltage_v)
        stale=await self.tick(170.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",stale.get("log_event",""))
        self.assertIsNone(host._research_mix_live_proof)
        actual_set=await self.app.execution_port.apply_intent(
            SimpleNamespace(requested_voltage_v=voltage))
        self.assertTrue(actual_set.verified)
        active=await self.tick(
            175.,output=True,current=.2,mix_voltage=voltage)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertEqual(host._research_mix_live_proof["native_stage_id"],
                         "mix_native")
        first_finish=self.wall_base+180.
        host._v2_runtime=FixedRuntime(
            analysis_at(first_finish,voltage=voltage,current=.2,
                        current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        holding=await self.tick(
            180.,output=True,current=.2,mix_voltage=voltage)
        self.assertEqual(host.current_stage,host.STAGE_MIX,holding)
        self.assertIn("V2_FINISH_HOLD_START",holding.get("log_event",""))
        deadline=180.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+deadline,voltage=voltage,current=.2,
                        current_min=.2,seconds_since_min=7200.))
        off_action=await self.tick(
            deadline,output=True,current=.2,mix_voltage=voltage)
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
            battery_v=voltage,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:logs.append(a),
            logger=logging.getLogger("test:reviewed-mix-method"))
        self.assertIsNotNone(host._research_mix_completed)
        self.assertEqual(host._research_mix_completed.native_stage_id,
                         "mix_native")
        self.assertEqual(port.physical[-1][0],"off")
        moved=await self.tick(deadline+5.,output=False)
        self.assertIn("mix_native -> reviewed_mix",moved.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,
                         mix_position+1)
        reviewed=await self.tick(deadline+6.,output=False)
        self.assertIn("reviewed_mix -> rest",reviewed.get("log_event",""))
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        self.assertIsNone(host._service_review_binding)
        self.assertEqual(host._v2_trace_session_id,outer_session)
        for t in (deadline+11.,deadline+16.,deadline+21.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if outcome.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertIn("RESEARCH_PROGRAM_FINISHED",outcome.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        expected=["diagnose","normal_main"]
        if any(event["stage"]=="service_analysis" for event in history):
            expected.append("service_analysis")
        expected.extend(["mix_native","reviewed_mix","rest","disposition"])
        self.assertEqual([e["stage"] for e in history],expected)
        decision=history[-1]["observed"]["service_disposition"]
        self.assertEqual(decision["original_verified_treatment_visits"],1)
        self.assertFalse(decision["chemical_restoration_proven"])
        self.assertFalse(decision["may_start_next_charge"])
        self.assertEqual([x[0] for x in port.physical].count("enable"),2)
        return host

    async def test_original_normal_then_actual_mix_off_and_d11(self):
        host=await self.complete_original_normal_to_mix()
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)

    async def test_original_normal_analytical_review_then_real_mix_and_d11(self):
        self.research.save(reviewed_normal_then_mix(
            version=2,analytical=True))
        self.pending.research_program_version=2
        host=await self.complete_original_normal_to_mix()
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[2]["stage"],"service_analysis")
        self.assertEqual(history[2]["next_stage"],"mix_native")
        self.assertEqual(history[2]["condition_evaluations"][0]["status"],
                         "MATCH")
        self.assertEqual([e["stage"] for e in history[-3:]],[
            "reviewed_mix","rest","disposition"])

    async def test_original_normal_then_conditioning_actual_mix_off_and_d11(self):
        self.native_library.save("nir_conditioning",1,{
            "schema":1,"base_recipe_id":"native_efb_conditioning",
            "execution_kind":"native_authority","overrides":{}})
        document=reviewed_normal_then_mix()
        document["version"]=2
        native=next(x for x in document["stages"]
                    if x["id"]=="mix_native")
        native["recipe"]={"name":"nir_conditioning","version":1}
        mix=next(x for x in document["stages"]
                 if x["id"]=="reviewed_mix")
        mix["method_reference"]="native_efb_conditioning"
        mix["method_profile"]={
            "kind":"native","document":native["recipe"]}
        self.research.save(document)
        self.pending.research_program_version=2
        self.conditioning_review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.CONDITIONING,
            recipe_scope="default",reviewed_at=985.,
            evidence=self.review_evidence)
        host=await self.complete_original_normal_to_mix(
            method_intent=ChargeIntent.CONDITIONING)
        self.assertEqual(host._v2_intent,ChargeIntent.NORMAL)
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["research_composite_session_v1"][
            "outer_start_intent"],"normal")
        self.assertEqual(raw["research_composite_session_v1"][
            "method_reviews_v1"][1]["intent"],"conditioning")


if __name__=="__main__":
    import unittest
    unittest.main()
