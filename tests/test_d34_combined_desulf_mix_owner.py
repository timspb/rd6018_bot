from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
import time
from types import SimpleNamespace
import logging

from tests import test_d34_one_start_original_desulf_budget as desulf
from tests import test_d34_one_start_original_mix as mix
from tests import test_d34_single_start_virtual_owner as base
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import MixObjective
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from battery_registry import record_service_review
from tests.test_start_transaction_service import FakeMessage
from application.start_transaction_service import start_profile_transactional_result
from application.mix_objective_binding import read_bound_mix_objective


def combined_program(version=1):
    doc=desulf.composite(version)
    doc["id"]="nir_desulf_mix_one_start"
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=12
    from copy import deepcopy
    mixed=mix.mixed_program(version)
    doc["stages"][2:2]=[
        deepcopy(mixed["stages"][1]),
        deepcopy(mixed["stages"][2]),
    ]
    doc["stages"][2]["limits"]["max_s"]=30000.
    return doc


class CombinedOriginalRecovery(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await desulf.OriginalDesulfOneStart.asyncSetUp(self)
        self.objective=MixObjective(
            "EFB","independent:electrolyte-stratification-review",
            True,True,True)
        from dataclasses import replace
        self.review_evidence=replace(self.review_evidence,
                                     mix_objective=self.objective)
        self.review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=self.review_evidence)
        self.native_library=NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts")
        self.native_library.save("nir_recovery",1,{
            "schema":1,"base_recipe_id":"native_efb_recovery",
            "execution_kind":"native_authority","overrides":{}})
        self.research.save(combined_program(1))
        from application.research_combined_recovery import reviewed_desulf_mix_program
        published=self.research.load("nir_desulf_mix_one_start",1)
        self.assertIsNotNone(reviewed_desulf_mix_program(published),
                             repr(published["bindings"]))
        self.pending.research_program_id="nir_desulf_mix_one_start"
        self.pending.research_program_version=1
        self.wall_base=time.time()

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

    async def tick(self,t,*,output=False,current=0.,mode=0,mix_voltage=None):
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
            from application.charge_session_tick import run_charge_session_tick
            return await run_charge_session_tick(
                self.app.charge_controller,voltage,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=native,is_cc=mode==1)

    async def through_desulf_and_native(self):
        from battery_registry import latest_service_review
        from application.research_combined_recovery import combined_scope
        record=await latest_service_review("efb-70")
        self.assertTrue(record.current)
        self.assertEqual(record.recipe_scope,combined_scope(
            self.research.load("nir_desulf_mix_one_start",1)))
        self.assertEqual(record.intent,self.pending.intent)
        self.assertEqual(record.condition,self.pending.condition)
        self.assertIsNotNone(record.evidence.reviewed_budget)
        self.assertIsNotNone(record.evidence.desulfation_domain)
        self.assertIsNotNone(record.evidence.mix_objective)
        self.assertEqual(record.evidence.method_reference,
                         self.research.load("nir_desulf_mix_one_start",1)[
                             "stages"][1]["method_reference"])
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        first=await self.tick(100.,output=False)
        self.assertIn("reviewed_desulf",first.get("log_event",""))
        on=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",on.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical[0][0],"enable")
        await self.tick(104.,output=True,current=.5)
        await self.tick(105.,output=False)
        completed=await self.tick(106.,output=False)
        self.assertIn("reviewed_desulf -> native_main",
                      completed.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,2)
        original_event=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(original_event["outcome"],"COMPLETED")
        self.assertFalse(original_event["observed"]["model_desulf"][
            "chemical_effect_qualified"])
        self.assertEqual(host._service_review_binding.scope,
                         "step:nir_budgeted_desulf:1")
        next_charge=await self.tick(107.,output=False)
        self.assertNotIn("RESEARCH_STOP",next_charge.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,"native_main")
        self.assertEqual(await read_bound_mix_objective(host),self.objective)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),2)
        return host

    async def test_real_original_budget_then_recovery_native_without_second_start(self):
        host=await self.through_desulf_and_native()
        self.assertEqual(host._v2_intent.value,"recovery")
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_recovery")
        self.assertEqual(host._research_sequence_cursor.position,2)
        self.assertIsNotNone(host._research_desulf_completed)

    async def original_mix_terminal(self):
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from application.controller_action_execution import execute_controller_action_batch
        from mix_active_authority import MixActiveTimeAuthority
        from application.research_mix_existing_owner import ResearchMixResult
        host=await self.through_desulf_and_native()
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"mixed-active-time.json",
            monotonic=time.monotonic,wall_time=time.time)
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
        self.assertNotIn("RESEARCH_STOP",second.get("log_event",""))
        self.assertEqual(host.current_stage,host.STAGE_MIX)
        self.assertIn("MIX_STARTED",second.get("log_event",""))
        self.assertIsNone(host._research_mix_completed)
        target=float(host._v2_target_voltage_v)
        applied=await self.app.execution_port.apply_intent(
            SimpleNamespace(requested_voltage_v=target))
        self.assertTrue(applied.verified)
        active=await self.tick(175.,output=True,current=.2,
                               mix_voltage=target)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertIsNotNone(host._research_mix_live_proof)
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+180.,voltage=target,
                        current=.2,current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        holding=await self.tick(180.,output=True,current=.2,
                                mix_voltage=target)
        self.assertIn("V2_FINISH_HOLD_START",holding.get("log_event",""))
        stop_at=180.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+stop_at,voltage=target,
                        current=.2,current_min=.2,seconds_since_min=7200.))
        output_actions=await self.tick(stop_at,output=True,current=.2,
                                       mix_voltage=target)
        self.assertEqual(host.current_stage,host.STAGE_SAFE_WAIT)
        self.assertTrue(output_actions["mix_final_off_proof_required"])
        port=self.app.execution_port

        async def original_virtual_off(actions,live,**kwargs):
            receipt=await port.disable(SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False,final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=receipt.verified,
                mix_final_off_evidence_id=receipt.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions=original_virtual_off
        logs=[]
        dispatched=await execute_controller_action_batch(
            output_actions,base.native_at(stop_at,output=True,current=.2),
            execution_port=port,controller=host,
            battery_v=target,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:logs.append(a),
            logger=logging.getLogger("test:combined-recovery"))
        self.assertIsInstance(host._research_mix_completed,ResearchMixResult)
        self.assertTrue(host._research_mix_completed.independent_mix_off_witness
                        .startswith("execution-port-off:"))
        return host,stop_at

    async def test_independent_desulf_budget_plus_real_native_mix_off_and_d18_completion(self):
        host,when=await self.original_mix_terminal()
        sid=host._v2_trace_session_id
        for stamp in (when+5.,when+6.,when+11.,when+16.,when+21.):
            outcome=await self.tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.position==len(
                    host._research_sequence_cursor.plan.steps):
                break
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","reviewed_desulf","native_main","reviewed_mix",
            "rest","disposition"])
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertTrue(history[1]["observed"]["model_desulf"][
            "budget_retirement_reference"])
        self.assertTrue(history[3]["observed"]["model_mix"][
            "independent_mix_off_witness"].startswith("execution-port-off:"))
        self.assertEqual([x[0] for x in self.app.execution_port.physical].count(
            "enable"),2)
        self.assertFalse(any(x.get("chemical_goal_qualified",False)
                             for x in (history[1]["observed"]["model_desulf"],)))
        assessment=history[-1]["observed"]["service_disposition"]
        self.assertEqual(assessment["original_verified_treatment_visits"],2)
        self.assertEqual(assessment["original_completed_capacity_visits"],0)
        self.assertEqual(assessment["recommended_next_action"],"REVIEW")
        self.assertFalse(assessment["chemical_restoration_proven"])
        self.assertFalse(assessment["treatment_causality_proven"])
        self.assertFalse(assessment["may_start_next_charge"])
        self.assertFalse(assessment["may_start_next_discharge"])

    async def test_missing_independent_mix_objective_denies_before_any_power(self):
        missing=replace(self.review_evidence,mix_objective=None)
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=990.,evidence=missing)
        rejected=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(rejected.started)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_missing_physical_budget_source_denies_before_any_power(self):
        self.app._research_desulf_budget_source=None
        rejected=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(rejected.started)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_superseded_original_recovery_review_blocks_next_native(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        await self.tick(104.,output=True,current=.5)
        await self.tick(105.,output=False)
        completed=await self.tick(106.,output=False)
        self.assertIn("reviewed_desulf -> native_main",
                      completed.get("log_event",""))
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=990.,evidence=self.review_evidence)
        rejected=await self.tick(107.,output=False)
        self.assertIn("RESEARCH_STOP",rejected.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)

    async def test_unverified_budgeted_desulf_stop_refuses_native_power(self):
        from application.start_transaction_service import start_profile_transactional_result
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        await self.tick(104.,output=True,current=.5)
        await self.tick(105.,output=False)
        rejected=await self.tick(106.,output=True,current=.2)
        self.assertIn("RESEARCH_STOP",rejected.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)

if __name__=="__main__":
    import unittest
    unittest.main()
