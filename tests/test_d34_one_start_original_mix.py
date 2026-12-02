"""Original D34 RECOVERY Native -> reviewed MIX: source-only virtual hardware.

No real node104, independent charger, output writer, fabricated MIX policy
or physical qualification. Existing battery registry and Native source used.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
import time

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from pb_domain import ChargeIntent,BatteryIdentity,BatteryChemistry,BatteryCondition
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment,ServiceReviewEvidence,MixObjective,
)
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from application.start_transaction_service import start_profile_transactional_result
from application.research_program_start import prepare_research_start
from application.research_mix_existing_owner import (
    reviewed_mix_pair,ResearchMixResult,record_original_mix_verified_off,
    original_mix_observed_live,verified_prior_mix,
)
from application.mix_objective_binding import read_bound_mix_objective
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from application.research_session_readback import inspect_existing_research_session
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_single_start_virtual_owner as base
from tests import test_d34_single_start_native_model as native_base


def mixed_program(revision=1):
    doc=native_base.whole_native(revision)
    doc["id"]="nir_recovery_mix"
    doc["limits"]["max_total_s"]=36000
    doc["stages"][1]["recipe"]={"name":"nir_recovery","version":1}
    doc["stages"][1]["limits"]["max_s"]=30000
    doc["stages"][1]["limits"]["voltage_v"]=17.5
    doc["stages"].insert(2,{
        "id":"reviewed_mix","operation":"mix",
        "method_reference":"native_efb_recovery",
        "method_profile":{
            "kind":"native",
            "document":{"name":"nir_recovery","version":1}},
        "limits":{"max_s":30,"voltage_v":17.5,"current_a":8.,
                  "temperature_c":44.,"max_sample_gap_s":10.},
    })
    return doc


class ExistingModelMixInOriginalOneStart(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await native_base.OriginalNativeWholeProfile.asyncSetUp(self)
        await database.close_db()
        self.original_db=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"mix.db")
        await init_battery_registry()
        self.battery=BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Virtual Maker","Model-EFB")
        await upsert_battery(self.battery,updated_at=900.)
        self.objective=MixObjective(
            "EFB","independent:electrolyte-stratification-review",
            True,True,True)
        self.review_evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.INSUFFICIENT,
            history_kind="confirmed_loss",
            dangerous_defect=False,
            function_reference="independent:capacity-record",
            history_reference="independent:case-history",
            method_reference="independent:charge-method",
            domain_reference="independent:reviewed-envelope",
            defect_reference="independent:physical-inspection",
            mix_objective=self.objective)
        self.review_id=await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="default",reviewed_at=950.,
            evidence=self.review_evidence)
        self.pending.intent=ChargeIntent.RECOVERY
        self.pending.research_program_id="nir_recovery_mix"
        self.pending.research_program_version=1
        self.native_library=NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts")
        self.native_library.save("nir_recovery",1,{
            "schema":1,"base_recipe_id":"native_efb_recovery",
            "execution_kind":"native_authority","overrides":{}})
        self.research.save(mixed_program(1))
        self.research.save(mixed_program(2))
        # Unpatch only the legacy test's synthetic outer review. For MIX the
        # actual SQLite assessment and its current review identity are used.
        self._patches[1].stop()

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.original_db

    async def test_source_pins_original_method_and_real_review(self):
        publication=self.research.load("nir_recovery_mix",1)
        native,mix=reviewed_mix_pair(publication)
        self.assertEqual(native["id"],"native_main")
        self.assertEqual(mix["method_reference"],"native_efb_recovery")
        self.assertEqual(publication["bindings"]["reviewed_mix"]["source_recipe"],
                         "native_efb_recovery")
        self.assertIsNotNone(prepare_research_start(self.app,self.pending))

    async def test_one_original_start_and_same_owner_native_method(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        self.assertEqual(host._service_review_binding.scope,"default")
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        enabled=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",enabled.get("log_event",""))
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical],["enable"])
        self.assertEqual(
            host._native_recipe_session_selection.base_recipe_id,
            "native_efb_recovery")
        self.assertEqual(await read_bound_mix_objective(host),self.objective)

    async def tick(self,t,*,output=False,current=0.,mode=0,mix_voltage=None):
        report=base.native_at(t,output=output,current=current,mode=mode)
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
            from application.charge_session_tick import run_charge_session_tick
            return await run_charge_session_tick(
                self.app.charge_controller,voltage,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=report,is_cc=mode==1)

    async def test_original_main_owner_enters_mix_on_actual_native_tail(self):
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from runtime.charge.decisions import AuthorityAction
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        initial=await self.tick(105.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",initial.get("log_event",""))
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        from mix_active_authority import MixActiveTimeAuthority
        host._mix_active_authority=MixActiveTimeAuthority(
            path=Path(self.root.name)/"mix-active-clock.json",
            monotonic=lambda:time.monotonic(),
            wall_time=lambda:time.time())
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(
            analysis_at(14000.,voltage=14.7,current=.2,current_min=.2,
                        seconds_since_min=3*3600.))
        # Two original independently coherent Native measurement cohorts,
        # not direct D34 injection of an ENTER_MIX action.
        first=await self.tick(130.,output=True,current=.2)
        self.assertEqual(host.current_stage,host.STAGE_MAIN,first)
        second=await self.tick(160.,output=True,current=.2)
        self.assertEqual(host.current_stage,host.STAGE_MIX,second)
        self.assertIn("MIX_STARTED",second.get("log_event",""))
        self.assertEqual(second.get("set_voltage") is not None,True)
        self.assertEqual(second.get("set_current") is not None,True)
        self.assertEqual(host._research_sequence_cursor.position,1)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)
        # Original MIX stage is not a D18 result until its OWN physically
        # verified terminal SAFE_WAIT OFF; current D34 cursor does not move.
        self.assertIsNone(host._research_mix_completed)

    async def _run_original_mix_to_verified_off(self):
        from types import SimpleNamespace
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from runtime.charge.strategy.mix_variables import mix_finish_hold_seconds
        from recovery_policy import RecoveryDecision
        from signal_analyzer import SignalEvent
        from application.controller_action_execution import (
            execute_controller_action_batch,
        )
        import logging
        await self.test_original_main_owner_enters_mix_on_actual_native_tail()
        host=self.app.charge_controller
        mix_target=float(host._v2_target_voltage_v)
        # Original MIX decision is not evidence that the hardware changed:
        # stale MAIN setpoint cannot be counted as MIX exposure.
        stale=await self.tick(170.,output=True,current=.2)
        self.assertNotIn("RESEARCH_STOP",stale.get("log_event",""))
        self.assertIsNone(host._research_mix_live_proof)
        # Simulated physical SET via original selected port, followed by
        # fresh Native readback at the MIX workpoint.
        sent=await self.app.execution_port.apply_intent(
            SimpleNamespace(requested_voltage_v=mix_target))
        self.assertTrue(sent.verified)
        active=await self.tick(175.,output=True,current=.2,
                               mix_voltage=mix_target)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        self.assertIsNotNone(host._research_mix_live_proof)
        self.assertEqual(host._research_mix_live_proof["native_stage_id"],
                         "native_main")
        self.assertIsNone(host._research_mix_completed)
        # Original MIX owner, not D34, detects finish/reversal and holds
        # according to its established time authority and approved recipe.
        first_finish=self.wall_base+180.
        host._v2_runtime=FixedRuntime(
            analysis_at(first_finish,voltage=mix_target,current=.2,
                        current_min=.2,seconds_since_min=7200.,
                        events={SignalEvent.CURRENT_REVERSAL_CONFIRMED,
                                SignalEvent.END_OF_CHARGE_LIKELY}),
            decision=RecoveryDecision.FINISH_STAGE)
        holding=await self.tick(180.,output=True,current=.2,
                                mix_voltage=mix_target)
        self.assertEqual(host.current_stage,host.STAGE_MIX,holding)
        self.assertIn("V2_FINISH_HOLD_START",holding.get("log_event",""))
        hold_done=180.+mix_finish_hold_seconds()+1.
        host._v2_runtime=FixedRuntime(
            analysis_at(self.wall_base+hold_done,voltage=mix_target,
                        current=.2,current_min=.2,seconds_since_min=7200.))
        off_action=await self.tick(hold_done,output=True,current=.2,
                                   mix_voltage=mix_target)
        self.assertEqual(host.current_stage,host.STAGE_SAFE_WAIT,off_action)
        self.assertTrue(off_action["mix_final_off_proof_required"])
        self.assertIsNone(host._research_mix_completed)
        port=self.app.execution_port
        async def original_virtual_off(actions,live,**kwargs):
            result=await port.disable(SimpleNamespace(requested_voltage_v=0.))
            return SimpleNamespace(
                enabled=False,final_targets_missing=False,
                final_verification_failed=False,
                mix_final_off_confirmed=result.verified,
                mix_final_off_evidence_id=result.native_off_witness_reference,
                mix_final_off_observed_upper_s=.1)
        port.execute_controller_actions=original_virtual_off
        logs=[]
        # THE ORIGINAL ACTION DISPATCHER receives the independently
        # confirmed post-command physical OFF from its virtual port.
        dispatched=await execute_controller_action_batch(
            off_action,base.native_at(hold_done,output=True,current=.2),
            execution_port=port,controller=host,
            battery_v=mix_target,current=.2,temp=25.,ah=1.,
            max_stage_current_a=8.,recipe_voltage_ceiling_v=17.5,
            notify=lambda *a,**kw:None,log_event=lambda *a:logs.append(a),
            logger=logging.getLogger("test:research-mix-virtual"))
        self.assertIsInstance(host._research_mix_completed,ResearchMixResult)
        self.assertTrue(
            host._research_mix_completed.independent_mix_off_witness
            .startswith("execution-port-off:"))
        self.assertEqual(port.physical[-1][0],"off")
        self.assertIn("MIX_FINAL_SAFE_WAIT_OFF_CONFIRMED",logs[-1][-1])
        self.assertEqual(host._research_sequence_cursor.position,1)
        return host,hold_done

    async def test_original_mix_native_workpoint_and_verified_off_capture(self):
        host,when=await self._run_original_mix_to_verified_off()
        self.assertEqual(host.current_stage,host.STAGE_SAFE_WAIT)
        self.assertIsNotNone(host._research_mix_completed)
        self.assertGreater(when,180.)

    async def test_d18_review_consumes_original_mix_only_after_terminal_off(self):
        # Original MIX was actually executed in the virtual Native trace.
        # Its existing physically verified SAFE_WAIT OFF is THE terminal
        # event for this research treatment. The ordinary FINAL SAFE_WAIT
        # may next enable storage; D34 instead transitions to OFF REST.
        # Never fabricate an extra Normal terminal, full SOC or capacity.
        host,finish_at=await self._run_original_mix_to_verified_off()
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertNotIn("normal_terminal_off_observed_v1",raw)
        self.assertEqual(raw["stage"],host.STAGE_SAFE_WAIT)
        self.assertEqual(
            raw["research_composite_session_v1"]["completed_mix_physical_off"]
                ["independent_mix_off_witness"],
            host._research_mix_completed.independent_mix_off_witness)
        self.assertEqual(host._research_sequence_cursor.position,1)
        moved=await self.tick(finish_at+5.,output=False)
        self.assertIn("native_main -> reviewed_mix",moved.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,2)
        reviewed=await self.tick(finish_at+6.,output=False)
        self.assertIn("reviewed_mix -> rest",reviewed.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,3)
        await self.tick(finish_at+11.,output=False)
        await self.tick(finish_at+16.,output=False)
        finished=await self.tick(finish_at+21.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)
        recorded=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_recovery_mix",1))
        self.assertEqual(recorded["status"],"RECIPE_SEQUENCE_FINISHED")
        reviewed_event=next(x for x in recorded["events"]
                            if x["stage"]=="reviewed_mix")
        self.assertEqual(reviewed_event["outcome"],"COMPLETED")
        evidence=reviewed_event["observed"]["model_mix"]
        self.assertEqual(
            evidence["independent_mix_off_witness"],
            host._research_mix_completed.independent_mix_off_witness)
        self.assertEqual(evidence["method_reference"],"native_efb_recovery")
        self.assertFalse(recorded["chemical_goal_qualified"])

    async def test_corrupted_original_mix_checkpoint_cannot_authorize_rest(self):
        import json
        host,finish_at=await self._run_original_mix_to_verified_off()
        raw=json.loads(self.session_file.read_text(encoding="utf-8"))
        raw["research_composite_session_v1"]["completed_mix_physical_off"][
            "battery_id"]="other-battery"
        self.session_file.write_text(json.dumps(raw),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"MIX physical OFF checkpoint"):
            inspect_existing_research_session(
                path=self.session_file,kind="composite",
                session_id=host._research_session_id,
                program=self.research.load("nir_recovery_mix",1))
        events=[x[0] for x in self.app.execution_port.physical]
        self.assertEqual(events.count("enable"),1)
        self.assertIsNone(host._research_native_terminal_off
                          if hasattr(host,"_research_native_terminal_off")
                          else None)

    async def test_missing_fresh_native_off_latches_and_never_reenables(self):
        host,finish_at=await self._run_original_mix_to_verified_off()
        original_enable_count=sum(
            x[0]=="enable" for x in self.app.execution_port.physical)
        # Native R18 still ON after a *command* ACK is not valid post-OFF.
        denied=await self.tick(finish_at+5.,output=True,current=.2)
        self.assertIn("RESEARCH_STOP",denied["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertIsNone(host._research_native_terminal_off
                          if hasattr(host,"_research_native_terminal_off")
                          else None)
        await self.tick(finish_at+6.,output=False)
        self.assertEqual(sum(
            x[0]=="enable" for x in self.app.execution_port.physical),
            original_enable_count)

    async def test_missing_current_review_denies_any_energization(self):
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            reviewed_at=975.,evidence=replace(
                self.review_evidence,mix_objective=None))
        denied=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(denied.started)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_research_scope_not_blanket_waiver_for_other_programs(self):
        from application.research_mix_existing_owner import (
            research_native_scope_in_document,
        )
        self.assertFalse(research_native_scope_in_document(
            {},type("Review",(),{"scope":"default"})(),{}))


if __name__=="__main__":
    import unittest
    unittest.main()
