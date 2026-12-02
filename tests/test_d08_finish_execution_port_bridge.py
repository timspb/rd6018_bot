"""Original FINISH physical chain: one managed port, one ESPDirect transport.

No hardware contact: only the returned Native transport methods are faked.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from application.execution_port import ExecutionPort
from hass_api import HassClient
from runtime.safety.runtime_guard import RuntimeSafetyGuard
from runtime.physical.connectors.esp_direct import ESPDirectConnector


class FinishExecutionPortChainTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_chain_delegates_one_arm_and_clear(self):
        actions=[]
        async def service(*,action,request_id,budget_ms=None):
            actions.append((action,request_id,budget_ms))
            return {"request_id":request_id,"armed":action=="arm",
                    "tripped":False,
                    "remaining_s":budget_ms/1000 if action=="arm" else 0.}
        transport=SimpleNamespace(
            dispatch_finish_watchdog_action=AsyncMock(side_effect=service),
            get_finish_watchdog_native=AsyncMock(
                return_value={"armed":False,"tripped":False}))
        # Only the existing ESPDirect type can provide these Native actions.
        connector=object.__new__(ESPDirectConnector)
        connector.transport=transport
        client=HassClient(base_url="",token="",backend=connector)
        guard=RuntimeSafetyGuard(SimpleNamespace(hass=client))
        port=ExecutionPort(guard)
        self.assertEqual(await port.read_model_finish_watchdog(),
                         {"armed":False,"tripped":False})
        arm=await port.execute_model_finish_watchdog_action(
            action="arm",request_id="finish-test",budget_ms=45000)
        self.assertTrue(arm["armed"])
        cleared=await port.execute_model_finish_watchdog_action(
            action="clear",request_id="finish-test")
        self.assertFalse(cleared["armed"])
        self.assertEqual(actions,[("arm","finish-test",45000),
                                  ("clear","finish-test",None)])
        self.assertIsNone(await port.execute_model_finish_watchdog_action(
            action="recover",request_id="recovery-unauthorized"))
        self.assertEqual(len(actions),2)

    async def test_ha_only_transport_cannot_claim_native_watchdog(self):
        client=HassClient(base_url="",token="",backend=None)
        guard=RuntimeSafetyGuard(SimpleNamespace(hass=client))
        port=ExecutionPort(guard)
        self.assertIsNone(await port.read_model_finish_watchdog())
        self.assertIsNone(await port.execute_model_finish_watchdog_action(
            action="arm",request_id="finish-test",budget_ms=45000))


if __name__=="__main__":
    unittest.main()
