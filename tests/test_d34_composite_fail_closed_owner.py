"""D34 single START containment: Native loss and OFF outcome uncertainty."""
from __future__ import annotations

from unittest.mock import patch,AsyncMock

from application.charge_session_tick import run_charge_session_tick
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_single_start_virtual_owner import OriginalStartCompositionAcceptance


class ResearchSingleOwnerSafety(OriginalStartCompositionAcceptance):
    async def _energize_after_original_diagnostics(self):
        message=FakeMessage()
        answer=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(answer.started,(answer,message.answers))
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100,output=False)
        await self.tick(101,output=False)
        self.assertEqual(self.app.execution_port.physical[0][0],"enable")
        return host

    async def test_pinned_stage_current_ceiling_denies_unsafe_first_SET(self):
        from tests.test_d34_single_start_virtual_owner import research_doc
        draft=research_doc(3)
        draft["stages"][1]["limits"]["current_a"]=1.
        self.research.save(draft)
        self.pending.research_program_version=3
        message=FakeMessage()
        answer=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertFalse(answer.started)
        self.assertIn("Iset exceeds research stage",answer.reason)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_native_missing_causes_original_port_OFF_and_halted_cursor(self):
        host=await self._energize_after_original_diagnostics()
        with patch("application.research_program_tick.time.monotonic",
                   return_value=105.):
            outcome=await run_charge_session_tick(
                host,14.7,.9,25.,True,0.5,True,native_live={})
        self.assertIn("RESEARCH_STOP",outcome["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(self.app.execution_port.physical[1][0],
                         "containment_off")
        await self.tick(110,output=False)
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
        snapshot=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_single_start",1))
        self.assertEqual(snapshot["status"],"STOP_AND_REVIEW")

    async def test_failed_strict_OFF_keeps_write_ahead_pending_for_reconcile(self):
        host=await self._energize_after_original_diagnostics()
        self.app.execution_port.disable=AsyncMock(
            side_effect=RuntimeError("virtual OFF receipt transport unknown"))
        for index in range(5):
            at=106+5*index
            result=await self.tick(at,output=True,current=1.1-.1*index)
            if "RESEARCH_STOP" in result.get("log_event",""):
                break
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertIsNotNone(host._research_off_pending)
        snapshot=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_single_start",1))
        self.assertEqual(snapshot["status"],"RECONCILE_UNCERTAIN_OFF")
        self.assertIsNotNone(snapshot["pending_off_command"])
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical].count("enable"),1)
