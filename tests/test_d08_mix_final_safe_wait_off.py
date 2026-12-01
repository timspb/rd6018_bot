"""MIX->SAFE_WAIT terminal OFF uses sole ExecutionPort fresh Native R18 proof.

Real application dispatcher + VirtualESP/Modbus model, no real hardware.
Terminal SAFE_WAIT state mutation is OFF intent until this transaction.
"""
import asyncio
import logging
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
from application.controller_action_execution import execute_controller_action_batch


class MixSafeWaitNativeOFFTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.esp=VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port=build_port(self.esp,quarantine=False)
        self.controller=SimpleNamespace(current_stage="Safe Wait")
        self.notifications=[]
        self.logs=[]

    def valid(self):
        return {
            "turn_off":True,"mix_final_off_proof_required":True,
            "log_event":"START | V2_AUTHORITATIVE",
            "log_event_end":{
                "stage":"Mix Mode", "trigger":"confirmed_delta_finish_hold_complete",
            },
        }

    async def dispatch(self,*,actions=None,callback=True):
        task=None
        if callback:
            async def post_off():
                await asyncio.sleep(.01)
                self.esp.publish()
            task=asyncio.create_task(post_off())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",
                       .15 if callback else .005):
                return await execute_controller_action_batch(
                    actions if actions is not None else self.valid(),
                    await self.esp.get_all_live(),
                    execution_port=self.port,controller=self.controller,
                    battery_v=16.5,current=.3,temp=25.,ah=1.,
                    max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                    notify=lambda *a,**kw:self.notifications.append((a,kw)),
                    log_event=lambda *a:self.logs.append(a),
                    logger=logging.getLogger("test:mix-safe-wait"))
        finally:
            if task is not None:
                await task

    async def test_real_native_callback_after_mix_off_is_required_to_confirm(self):
        self.assertIsNone(await self.dispatch())
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.rd.fc03(18),(0,))
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(len(self.logs),1)
        self.assertIn("MIX_FINAL_SAFE_WAIT_OFF_CONFIRMED",self.logs[0][-1])
        self.assertIn("execution-port-off:",self.logs[0][-1])
        self.assertIn("measured_off_response_upper_s=",self.logs[0][-1])
        self.assertEqual(len(self.notifications),1)
        self.assertFalse(self.notifications[0][1]["critical"])
        self.assertIn("require separate measurements",self.notifications[0][0][0])

    async def test_ack_and_r18_zero_without_new_callback_are_not_physical_proof(self):
        with self.assertRaisesRegex(RuntimeError,"MIX SAFE_WAIT OFF lacks"):
            await self.dispatch(callback=False)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.rd.fc03(18),(0,))
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.logs,[])
        self.assertTrue(self.notifications[0][1]["critical"])

    async def test_mixed_energizing_actions_are_contained_not_executed(self):
        for extra in (
            {"turn_on":True},
            {"set_voltage":16.8},
            {"set_current":2.},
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
                with self.assertRaisesRegex(RuntimeError,"MIX SAFE_WAIT OFF lacks"):
                    await self.dispatch(actions={**self.valid(),**extra},callback=False)
                self.assertEqual(self.esp.commands,["OFF"])
                self.assertEqual(self.esp.rd.writes,[(18,0)])
                self.assertTrue(self.port.session_recovery_guard.quarantined)
                self.assertEqual(self.logs,[])

    async def test_fake_terminal_event_is_denied_by_existing_port(self):
        with self.assertRaisesRegex(RuntimeError,"MIX SAFE_WAIT OFF lacks"):
            await self.dispatch(actions={
                **self.valid(),"log_event":"UNREVIEWED",
            },callback=False)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertTrue(self.port.session_recovery_guard.quarantined)


if __name__=="__main__":
    unittest.main()
