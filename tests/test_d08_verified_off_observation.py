"""Ordinary OFF retains Safety path and optionally exposes same-client evidence."""
import time
import unittest
from application.execution_port import ExecutionPort
from application.execution_intent.models import ExecutionIntent,SafetyContext
from runtime.output.command_receipt import OutputCommandReceipt
from runtime.output.command_receipt_observation import observe_applied_off
from tests.test_b1037_same_client_native_off_readback import B1037OffPhaseTests


class VerifiedOffTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_off_and_optional_same_request_observation(self):
        fixture=B1037OffPhaseTests()
        for kind in ("valid","missing","foreign","nonzero","unverified","callback_error","legacy"):
            with self.subTest(kind=kind):
                transport=fixture.make_transport()
                class Owner:
                    calls=0
                    reads=0
                    async def turn_off(self):
                        self.calls+=1
                        self.receipt=OutputCommandReceipt("off",False,"APPLIED",0,time.monotonic(),7,"terminal")
                        if kind!="missing":
                            observe_applied_off(self.receipt,source_transport=transport,
                                source_client=object() if kind=="foreign" else transport.client)
                        fixture.emit(transport,(0,0.,.1) if kind=="nonzero" else (0,0.,0.))
                        return True
                    async def get_all_live(self):
                        self.reads+=1
                        return {"switch":"on" if kind=="unverified" else "off"}
                    def get_post_on_native_phase(self,receipt):
                        return transport.get_post_on_native_phase(receipt)
                owner=Owner()
                port=ExecutionPort(owner)
                seen=[]
                def callback(evidence):
                    seen.append(evidence)
                    if kind=="callback_error":raise RuntimeError("observer failed")
                options={} if kind=="legacy" else {"on_verified_off_observed":callback}
                result=await port.disable(ExecutionIntent(0.,0.,"RECIPE_OFF","decision",SafetyContext()),**options)
                self.assertEqual(owner.calls,1)
                self.assertEqual(owner.reads,1)
                self.assertEqual(result.verified,kind!="unverified")
                self.assertEqual(len(seen),int(kind in ("valid","callback_error")))
                if seen:
                    self.assertIs(seen[0].receipt,owner.receipt)
                    self.assertEqual(seen[0].native_report[0],0)
                    self.assertLess(seen[0].receipt.terminal_completed_monotonic,
                                    seen[0].native_report[1]["subscription_timestamp_monotonic"])
