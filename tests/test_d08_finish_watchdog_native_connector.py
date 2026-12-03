"""Native correlated FINISH action; no new physical owner or hardware use."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aioesphomeapi.model import UserServiceArgType

from runtime.physical.transports.esp128_finish_watchdog import (
    read_finish_watchdog_native,execute_finish_watchdog_action,
)


FIELDS={
    "finish_watchdog_armed":("BinarySensorInfo","BinarySensorState",False),
    "finish_watchdog_tripped":("BinarySensorInfo","BinarySensorState",False),
    "finish_watchdog_generation":("SensorInfo","SensorState",11.),
    "finish_watchdog_remaining":("SensorInfo","SensorState",0.),
    "finish_watchdog_request":("TextSensorInfo","TextSensorState","previous"),
}


def info(kind,oid):
    return type(kind,(),{"object_id":oid})()


class FakeTransport:
    def __init__(self):
        self.entities=[info(kind,oid) for oid,(kind,_,_) in FIELDS.items()]
        self.states={oid:value for oid,(_,_,value) in FIELDS.items()}
        self._native_connection_generation=3
        self._reconnecting_subscription=False
        self._ensure_state_subscription=AsyncMock()
        self.client=SimpleNamespace(execute_service=self.execute_service)
        self.services=[
            SimpleNamespace(name="rd6018_finish_watchdog_arm",args=[
                SimpleNamespace(name="request_id",type=UserServiceArgType.STRING),
                SimpleNamespace(name="budget_ms",type=UserServiceArgType.INT)]),
            SimpleNamespace(name="rd6018_finish_watchdog_clear",args=[
                SimpleNamespace(name="request_id",type=UserServiceArgType.STRING)]),
        ]
        self.calls=[]
        self.change=True
        self.age=0.1
        self.callback_stamp=time.monotonic()
        self.callback_stamps={}
        self.ages={}
        self.update_callbacks=True

    def _read_subscribed_state(self,oid,kind):
        entity_info,entity_state,_=FIELDS[oid]
        return self.states[oid],dict(
            source="esp_native_api",status="ok",
            native_type=entity_state,connection_generation=3,
            subscription_timestamp_monotonic=self.callback_stamps.get(
                oid,self.callback_stamp),
            age_s=self.ages.get(oid,self.age),
        )

    def execute_service(self,service,payload):
        self.calls.append((service.name,payload))
        if self.change:
            if self.update_callbacks:
                self.callback_stamp=time.monotonic()+0.001
            self.states["finish_watchdog_generation"]+=1
            if service.name.endswith("_arm"):
                self.states["finish_watchdog_armed"]=True
                self.states["finish_watchdog_remaining"]=payload["budget_ms"]/1000.
                self.states["finish_watchdog_request"]=payload["request_id"]
            else:
                self.states["finish_watchdog_armed"]=False
                self.states["finish_watchdog_remaining"]=0.


class WatchdogNativeActionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.t=FakeTransport()

    async def test_real_native_action_correlates_generation_and_id(self):
        accepted=await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",
            budget_ms=45000)
        self.assertIsNotNone(accepted)
        self.assertEqual(accepted["generation"],12)
        self.assertTrue(accepted["armed"])
        self.assertEqual(self.t.calls,[(
            "rd6018_finish_watchdog_arm",
            {"request_id":"finish-session-1","budget_ms":45000})])
        cleared=await execute_finish_watchdog_action(
            self.t,action="clear",request_id="finish-session-1")
        self.assertIsNotNone(cleared)
        self.assertFalse(cleared["armed"])

    async def test_clear_requires_same_request_and_zero_remaining(self):
        await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",budget_ms=45000)
        original=self.t.execute_service
        def changed_request(service,payload):
            original(service,payload)
            self.t.states["finish_watchdog_request"]="unrelated"
        self.t.client.execute_service=changed_request
        result=await execute_finish_watchdog_action(
            self.t,action="clear",request_id="finish-session-1")
        self.assertIsNone(result)

    async def test_clear_rejects_nonzero_remaining_even_after_new_generation(self):
        await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",budget_ms=45000)
        original=self.t.execute_service
        def stale_remaining(service,payload):
            original(service,payload)
            self.t.states["finish_watchdog_remaining"]=3.0
        self.t.client.execute_service=stale_remaining
        self.assertIsNone(await execute_finish_watchdog_action(
            self.t,action="clear",request_id="finish-session-1"))

    async def test_generation_changed_without_post_command_callback_is_not_ack(self):
        self.t.update_callbacks=False
        self.assertIsNone(await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",budget_ms=45000))
        self.assertEqual(len(self.t.calls),1)

    async def test_latched_request_identity_survives_without_fresh_republish(self):
        armed=await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",
            budget_ms=45000)
        self.assertIsNotNone(armed)
        # Exact ARM request is static on real ESP; only dynamic status must
        # refresh every ~1 s. Same connection generation and exact ID.
        self.t.ages["finish_watchdog_request"]=40.
        self.t.callback_stamps["finish_watchdog_request"]=(
            time.monotonic()-40.)
        active=await read_finish_watchdog_native(self.t)
        self.assertIsNotNone(active)
        self.assertEqual(active["request_id"],"finish-session-1")
        self.assertTrue(active["armed"])
        self.assertIsNotNone(await execute_finish_watchdog_action(
            self.t,action="clear",request_id="finish-session-1"))

    async def test_dynamic_watchdog_status_stale_even_if_request_is_latched(self):
        self.t.ages["finish_watchdog_request"]=30.
        self.t.ages["finish_watchdog_armed"]=6.
        self.assertIsNone(await read_finish_watchdog_native(self.t))

    async def test_missing_fresh_native_never_grants_arm(self):
        self.t.age=20.
        self.assertIsNone(await read_finish_watchdog_native(self.t))
        self.assertIsNone(await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",
            budget_ms=45000))
        self.assertEqual(self.t.calls,[])

    async def test_malformed_service_never_sends_command(self):
        self.t.services[0].args[1].type=UserServiceArgType.STRING
        self.assertIsNone(await execute_finish_watchdog_action(
            self.t,action="arm",request_id="finish-session-1",
            budget_ms=45000))
        self.assertEqual(self.t.calls,[])

    async def test_reconnect_after_subscription_invalidates_read(self):
        self.t._reconnecting_subscription=True
        self.assertIsNone(await read_finish_watchdog_native(self.t))
        self.assertEqual(self.t.calls,[])

    async def test_bad_request_id_is_rejected_without_transport_action(self):
        with self.assertRaises(ValueError):
            await execute_finish_watchdog_action(
                self.t,action="arm",request_id="bad;service",
                budget_ms=45000)
        self.assertEqual(self.t.calls,[])


if __name__=="__main__":
    unittest.main()
