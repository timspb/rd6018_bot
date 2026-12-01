"""Production restored terminal DONE ON -> canonical Native OFF owner.

Synthetic ESP callbacks, real SessionRecoveryService and ExecutionPort.
No production hardware, no new output or stage owner.
"""
import asyncio
import unittest
from unittest.mock import patch

from charge_controller import ManagedChargeController
from application.session_recovery_service import (
    SessionRecoveryService, SessionRecoveryObservation,
)
from tools.rd6018_full_stack_dryrun import VirtualESP,build_port


class TerminalDoneRestoreOffTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.esp=VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port=build_port(self.esp,quarantine=False)
        self.controller=ManagedChargeController(object())
        self.controller.current_stage=self.controller.STAGE_DONE
        self.controller._done_outcome_authoritative=True
        self.controller._done_completion_kind="terminal"
        self.controller._done_output_intent="off"

    async def run_cycle(self,*,callback=True,session_path="synthetic:no-production-session"):
        task=None
        if callback:
            async def post_off():
                await asyncio.sleep(.01)
                self.esp.publish()
            task=asyncio.create_task(post_off())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",
                       .15 if callback else .005):
                return await SessionRecoveryService.run_cycle(
                    observation=SessionRecoveryObservation(
                        output_on=True,current_a=1.,
                        temperature_available=True,
                        battery_voltage_v=13.0,
                        temperature_c=25.,amp_hours=1.,
                        is_cv=False,is_cc=True,input_voltage_v=24.),
                    controller=self.controller,
                    live=await self.esp.get_all_live(),
                    session_path=session_path,
                    minimum_input_voltage_v=0.,
                    execution_port_getter=lambda:self.port,
                    cap_current=lambda x:x,
                )
        finally:
            if task is not None:
                await task

    async def test_terminal_done_retained_on_is_physically_off_on_first_fresh_cycle(self):
        outcome=await self.run_cycle()
        self.assertFalse(outcome.output_on)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertFalse(self.controller._last_known_output_on)
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(len([x for x in outcome.effects if x.kind=="event"]),1)
        self.assertIn("TERMINAL_DONE_RESTORED_OUTPUT_OFF_CONFIRMED",
                      next(x.message for x in outcome.effects if x.kind=="event"))
        self.assertFalse(any(c in self.esp.commands for c in ("ON","SET")))
        self.assertEqual(self.controller.current_stage,self.controller.STAGE_DONE)

    async def test_no_fresh_native_callback_keeps_restored_on_unknown_and_quarantined(self):
        outcome=await self.run_cycle(callback=False)
        self.assertTrue(outcome.output_on)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertFalse(any(x.kind=="event" for x in outcome.effects))
        self.assertTrue(any(x.kind=="notify" and x.critical
                            for x in outcome.effects))

    async def test_authoritative_storage_done_on_is_not_mistaken_for_terminal(self):
        self.controller._done_completion_kind="storage"
        self.controller._done_output_intent="on"
        outcome=await self.run_cycle(callback=False)
        self.assertTrue(outcome.output_on)
        self.assertEqual(self.esp.commands,[])
        self.assertEqual(self.esp.rd.writes,[])
        self.assertFalse(self.port.session_recovery_guard.quarantined)

    async def test_cold_restart_idle_restores_terminal_document_then_contains_on(self):
        import tempfile
        from pathlib import Path
        from runtime.charge.link_session_recovery import RecoveryRoute
        self.controller.current_stage=self.controller.STAGE_IDLE
        restored=[]
        def restore(*args,**kwargs):
            restored.append(True)
            self.controller.current_stage=self.controller.STAGE_DONE
            self.controller._done_outcome_authoritative=True
            self.controller._done_completion_kind="terminal"
            self.controller._done_output_intent="off"
            return True,"synthetic:restored-done"
        self.controller.try_restore_session=restore
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"session.json"
            path.write_text("{}",encoding="utf-8")
            outcome=await self.run_cycle(session_path=str(path))
        self.assertEqual(restored,[True])
        self.assertIs(outcome.route,RecoveryRoute.IDLE_OUTPUT_ON)
        self.assertFalse(outcome.output_on)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertTrue(any("RESTORED_OUTPUT_OFF_CONFIRMED" in e.message
                            for e in outcome.effects if e.kind=="event"))

    async def test_cold_restart_idle_terminal_without_callback_quarantines(self):
        import tempfile
        from pathlib import Path
        self.controller.current_stage=self.controller.STAGE_IDLE
        def restore(*args,**kwargs):
            self.controller.current_stage=self.controller.STAGE_DONE
            self.controller._done_outcome_authoritative=True
            self.controller._done_completion_kind="terminal"
            self.controller._done_output_intent="off"
            return True,"synthetic:restored"
        self.controller.try_restore_session=restore
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"session.json"
            path.write_text("{}",encoding="utf-8")
            outcome=await self.run_cycle(callback=False,session_path=str(path))
        self.assertTrue(outcome.output_on)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertFalse(any(e.kind=="event" for e in outcome.effects))

    async def test_unqualified_storage_on_claim_does_not_skip_off(self):
        self.controller._done_completion_kind="storage"
        self.controller._done_output_intent="on"
        self.controller._done_outcome_authoritative=False
        outcome=await self.run_cycle()
        self.assertFalse(outcome.output_on)
        self.assertEqual(self.esp.commands,["OFF"])


if __name__=="__main__":
    unittest.main()
