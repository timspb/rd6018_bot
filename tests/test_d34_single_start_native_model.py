"""D34 one START -> original Native NORMAL model stage, not a surrogate SET.

Source-only synthetic hardware. Positive virtual enable uses original START
ExecutionPort and native profile target; original charge-session tick owns the
main-stage decision and original Normal terminal writer owns OFF provenance.
Terminal endpoint here is injected by calling the *original* terminal owner,
not proof the synthetic waveform met a manufacturer's full-charge criterion.
"""
from __future__ import annotations

import time
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock

from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from application.start_transaction_service import start_profile_transactional_result
from application.charge_session_tick import run_charge_session_tick
from application.research_session_readback import inspect_existing_research_session
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_single_start_virtual_owner as base


def whole_native(version:int):
    return {
        "id":"nir_full_native","version":version,"battery_id":"efb-70",
        "purpose":"research","limits":{"max_total_s":3600,"max_transitions":8},
        "stages":[
            {"id":"diagnose","operation":"diagnostics",
             "limits":{"max_s":20}},
            {"id":"native_main","operation":"native",
             "recipe":{"name":"nir_native","version":1},
             "limits":{"max_s":1200,"current_a":8.0,
                       "voltage_v":15.5,"max_sample_gap_s":10.}},
            {"id":"rest","operation":"rest","working_s":4,
             "limits":{"max_s":60}},
            {"id":"disposition","operation":"disposition",
             "limits":{"max_s":20}},
        ],
    }


class OriginalNativeWholeProfile(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalStartCompositionAcceptance.asyncSetUp(self)
        self.pending.intent=ChargeIntent.NORMAL
        self.pending.research_program_id="nir_full_native"
        self.pending.research_program_version=1
        NativeRecipeDraftLibrary(
            Path(self.root.name)/"native_recipe_drafts").save(
            "nir_native",1,{
                "schema":1,"base_recipe_id":"native_efb_normal",
                "execution_kind":"native_authority","overrides":{}})
        self.research.save(whole_native(1))
        self.research.save(whole_native(2))
        self.wall_base=time.time()
        self.original_off_patch=patch(
            "application.main_post_off_rest_receipt.SESSION_FILE",
            str(self.session_file))
        self.original_off_patch.start()
        self.addCleanup(self.original_off_patch.stop)

    async def asyncTearDown(self):
        import database
        await database.close_db()

    async def tick(self,t,*,output=False,current=0.,mode=0):
        report=base.native_at(t,output=output,current=current,mode=mode)
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(self.wall_base+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,14.7,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=report,is_cc=mode==1)

    async def begin_native(self,version=1):
        self.pending.research_program_version=version
        message=FakeMessage()
        admitted=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(admitted.started,(admitted,message.answers))
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertEqual(self.app.execution_port.physical,[])
        diagnostic=await self.tick(100.,output=False)
        self.assertIn("native_main",diagnostic.get("log_event",""))
        enabled=await self.tick(101.,output=False)
        self.assertEqual(enabled,{})
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical],
            ["enable"])
        self.assertIsNotNone(host._research_native_stage_binding)
        self.assertIsNone(host._research_native_enable_pending)
        self.assertEqual(
            host._native_recipe_session_selection.base_recipe_id,
            "native_efb_normal")
        return host

    async def test_native_first_ON_under_original_start_and_one_owner_tick(self):
        from dataclasses import replace
        from application.research_native_existing_owner import (
            original_main_guard_owns_current_stage,
        )
        host=await self.begin_native()
        self.assertTrue(original_main_guard_owns_current_stage(host))
        cursor=host._research_sequence_cursor
        host.current_stage=host.STAGE_COOLING
        self.assertFalse(original_main_guard_owns_current_stage(host))
        host.current_stage=host.STAGE_MAIN
        host._research_sequence_cursor=replace(cursor,halted=True)
        self.assertFalse(original_main_guard_owns_current_stage(host))
        host._research_sequence_cursor=cursor
        actions=await self.tick(105.,output=True,current=.9)
        self.assertNotIn("RESEARCH_STOP",actions.get("log_event",""))
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        self.assertEqual(host._research_sequence_cursor.position,1)

    async def test_original_normal_terminal_OFF_requires_real_canonical_CAS(self):
        for version in (1,2):
            with self.subTest(version=version):
                host=await self.begin_native(version)
                # The original Normal method owner, not D34, proposes the
                # terminal OFF after its method endpoint. This fixture invokes
                # that owner directly: manufacturer tail is NOT proven.
                end_time=self.wall_base+120.
                actions={}
                complete_normal_charge(
                    host,actions=actions,now=end_time,
                    voltage=14.7,current=.7,temp=25.,ah=.08,
                    reason="virtual_original_normal_owner_endpoint")
                self.assertTrue(actions["normal_completion_off_proof_required"])
                self.assertEqual(host.current_stage,host.STAGE_DONE)
                # Mere logical Done + fresh OFF must NEVER advance D18.
                pending=await self.tick(121.,output=False)
                self.assertIn("OFF_REVIEW_PENDING",pending.get("log_event",""))
                self.assertEqual(host._research_sequence_cursor.position,1)
                # This CAS is the existing original physical OFF witness sink.
                # A virtual OFF command is executed through the same port.
                await self.app.execution_port.request_verified_off()
                verified=persist_normal_terminal_off_observation(
                    host,witness="execution-port-off:synthetic-original",
                    observed_at_s=self.wall_base+122.,
                    session_file=self.session_file)
                self.assertTrue(verified)
                advanced=await self.tick(123.,output=False)
                self.assertIn("native_main -> rest",advanced.get("log_event",""))
                self.assertEqual(host._research_sequence_cursor.position,2)
                self.assertEqual(host.current_stage,host.STAGE_PREP)
                self.assertIsNone(host._native_recipe_session_selection)
                import json
                before=json.loads(self.session_file.read_text(encoding="utf-8"))
                await self.tick(125.,output=False)
                passive=json.loads(self.session_file.read_text(encoding="utf-8"))
                self.assertGreater(passive["saved_at"],before["saved_at"])
                self.assertEqual(passive["research_composite_session_v1"]["current_stage"],"rest")
                # Actual original START/CAS/D18 checkpoint, not a hand-built
                # observer fixture. POSIX is the installed D063 environment.
                import os
                if os.name=="posix":
                    from tools.voltage_relaxation_sidecar import validated_session
                    state=validated_session(passive,
                        file_mtime_s=passive["saved_at"],
                        observed_at_s=self.wall_base+125.)
                    self.assertIsNotNone(state)
                    self.assertEqual(state["safe_wait_epoch_s"],self.wall_base+122.)
                    self.assertEqual(state["session_id"],host._research_session_id)
                await self.tick(130.,output=False)
                finished=await self.tick(135.,output=False)
                self.assertIn("RESEARCH_PROGRAM_FINISHED",
                              finished.get("log_event",""))
                recorded=inspect_existing_research_session(
                    path=self.session_file,kind="composite",
                    session_id=host._research_session_id,
                    program=self.research.load("nir_full_native",version))
                native=next(x for x in recorded["events"]
                            if x["stage"]=="native_main")
                self.assertEqual(native["outcome"],"COMPLETED")
                self.assertEqual(
                    native["verified_off_reference"],
                    "execution-port-off:synthetic-original")
                self.assertFalse(recorded["physical_output_off_confirmed_now"])
                # New iteration gets fresh original START in same isolated
                # test root, no hot hardware; clear fake fixtures/canonical
                # file deliberately rather than reusing a terminal session.
                host._research_sequence_cursor=None
                host.stop(clear_session=False)
                self.session_file.unlink(missing_ok=True)
                self.app.execution_port.physical.clear()

    async def test_uncertain_original_Native_enable_is_durable_and_not_replayed(self):
        host_message=FakeMessage()
        admitted=await start_profile_transactional_result(
            self.app,host_message,self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        self.app.execution_port.enable=AsyncMock(
            side_effect=TimeoutError("virtual Native first ON result unknown"))
        rejected=await self.tick(101.,output=False)
        self.assertIn("RESEARCH_STOP",rejected["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertIsNotNone(host._research_native_enable_pending)
        self.assertEqual(self.app.execution_port.enable.await_count,1)
        self.assertEqual(self.app.execution_port.physical[0][0],
                         "containment_off")
        await self.tick(105.,output=False)
        self.assertEqual(self.app.execution_port.enable.await_count,1)
        readback=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_full_native",1))
        self.assertEqual(readback["status"],"RECONCILE_UNCERTAIN_ON")
        self.assertIsNotNone(readback["pending_native_enable_command"])
        self.assertFalse(readback["physical_start_authorized"])

    async def test_original_Done_rejects_competing_START_before_D18_OFF_review(self):
        host=await self.begin_native()
        actions={}
        complete_normal_charge(
            host,actions=actions,now=self.wall_base+120.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="synthetic_original_terminal_waiting_for_OFF")
        self.assertEqual(host.current_stage,host.STAGE_DONE)
        repeated=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(repeated.started)
        self.assertEqual(repeated.reason,"research_composite_still_active")

    async def test_negative_recovery_native_method_rejected_before_enable(self):
        self.pending.intent=ChargeIntent.RECOVERY
        message=FakeMessage()
        outcome=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertFalse(outcome.started)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())


if __name__=="__main__":
    import unittest
    unittest.main()
