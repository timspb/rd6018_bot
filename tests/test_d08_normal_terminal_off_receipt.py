"""NORMAL electrical endpoint -> actual ExecutionPort post-OFF proof.

Exercises real application dispatcher with fake Native ESP callbacks. No
hardware, node104, second output owner or inferred manufacturer FINISH.
"""
import asyncio
import logging
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
from application.controller_action_execution import execute_controller_action_batch


class NormalTerminalOffReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.esp=VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port=build_port(self.esp,quarantine=False)
        self.controller=SimpleNamespace(current_stage="Done")
        self.logs=[]
        self.notifications=[]

    def actions(self):
        return {
            "turn_off":True,
            "normal_completion_off_proof_required":True,
            "log_event":"NORMAL_MAIN_ENDPOINT_OFF_REQUESTED",
            "service_followup":{
                "manufacturer_finish_complete":False,
                "physical_off_proven":False,
            },
        }

    async def execute(self,actions=None,callback=True):
        task=None
        if callback:
            async def post_off_callback():
                await asyncio.sleep(.01)
                self.esp.publish()
            task=asyncio.create_task(post_off_callback())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",
                       .12 if callback else .005):
                return await execute_controller_action_batch(
                    self.actions() if actions is None else actions,
                    await self.esp.get_all_live(),
                    execution_port=self.port,controller=self.controller,
                    battery_v=14.1,current=.2,temp=25.,ah=2.,
                    max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                    notify=lambda *a,**kw:self.notifications.append((a,kw)),
                    log_event=lambda *a:self.logs.append(a),
                    logger=logging.getLogger("test:normal-terminal"))
        finally:
            if task is not None:
                await task

    async def test_real_native_off_receipt_is_logged_only_after_callback(self):
        result=await self.execute()
        self.assertIsNone(result)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.rd.fc03(18),(0,))
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(len(self.logs),1)
        self.assertIn("NORMAL_CHARGE_COMPLETE | TERMINAL_OFF_CONFIRMED",
                      self.logs[0][-1])
        self.assertIn("execution-port-off:",self.logs[0][-1])
        self.assertIn("measured_off_response_upper_s=",self.logs[0][-1])
        self.assertEqual(len(self.notifications),1)
        self.assertIn("Output OFF confirmed",self.notifications[0][0][0])
        self.assertFalse(self.notifications[0][1]["critical"])
        self.assertNotIn("manufacturer_finish_complete=True",
                         self.logs[0][-1])

    async def test_lost_native_callback_quarantines_even_if_command_ack_off(self):
        with self.assertRaisesRegex(RuntimeError,"physical terminal OFF not confirmed"):
            await self.execute(callback=False)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(len(self.notifications),1)
        self.assertTrue(self.notifications[0][1]["critical"])
        self.assertEqual(self.logs,[])

    async def test_mixed_energizing_packet_never_crosses_terminal_off_branch(self):
        for extra in (
            {"turn_on":True},
            {"set_voltage":15.0},
            {"set_current":2.0},
            {"verified_enable_transition":{"kind":"fake"}},
            {"desulf_verified_current_reduction":{"fake":True}},
        ):
            with self.subTest(extra=extra):
                self.esp=VirtualESP()
                self.assertTrue(self.esp.arm_managed())
                self.assertTrue(await self.esp.turn_on())
                self.esp.commands.clear()
                self.esp.rd.writes.clear()
                self.port=build_port(self.esp,quarantine=False)
                self.logs.clear()
                self.notifications.clear()
                with self.assertRaisesRegex(
                        RuntimeError,"physical terminal OFF not confirmed"):
                    await self.execute({**self.actions(),**extra},
                                       callback=False)
                self.assertTrue(self.port.session_recovery_guard.quarantined)
                self.assertEqual(self.esp.commands,["OFF"])
                self.assertEqual(self.esp.rd.writes,[(18,0)])
                self.assertEqual(self.logs,[])

    async def test_fake_terminal_marker_without_main_completion_is_denied(self):
        with self.assertRaisesRegex(RuntimeError,"physical terminal OFF not confirmed"):
            await self.execute({
                "turn_off":True,
                "normal_completion_off_proof_required":True,
                "log_event":"UNREVIEWED",
            },callback=False)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_off_request_remains_without_a_terminal_receipt_marker(self):
        result=await self.execute({"turn_off":True},callback=False)
        self.assertIsNone(result)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.logs,[])


if __name__=="__main__":
    unittest.main()
