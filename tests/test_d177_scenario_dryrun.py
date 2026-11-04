import asyncio
import json
import unittest
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.scenario_dryrun import Fault, report_json, simulate_recipe


def recipe():
    return parse_recipe({"id":"virtual-full","version":1,"steps":[
        {"action":"set","params":{"voltage_v":14.6,"current_a":1.0},"until":{"after_seconds":2}},
        {"action":"off","params":{},"until":{"after_seconds":2}},
        {"action":"wait","params":{},"until":{"after_seconds":2}},
        {"action":"set","params":{"voltage_v":14.7,"current_a":1.0},"until":{"after_seconds":2}},
    ]},max_voltage_v=15.5,max_current_a=7.2)


class ScenarioTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_recipe_runs_with_canonical_adapter(self):
        report=await simulate_recipe(recipe(),horizon_s=12,tick_s=2)
        self.assertTrue(report["completed"])
        self.assertEqual(report["reason"],"recipe_completed")
        self.assertEqual([x["event"] for x in report["events"] if x["event"] in ("set","off","enable")],
                         ["set","off","set","enable","off"])
        self.assertFalse(report["physical_actuation"])
        self.assertTrue(json.loads(report_json(report))["synthetic"])

    async def test_lost_off_ack_halts_and_preserves_pending(self):
        report=await simulate_recipe(recipe(),horizon_s=12,tick_s=2,faults=(Fault(2,"ack_lost"),))
        self.assertEqual(report["reason"],"unverified_receipt")
        self.assertFalse(report["completed"])
        self.assertIsNotNone(report["pending_action"])
        self.assertEqual(sum(e["event"]=="off" for e in report["events"]),1)
        self.assertNotIn("enable",[e["event"] for e in report["events"]])

    async def test_injected_faults_block_later_steps(self):
        for kind,expect in (("native_disconnect","telemetry_unavailable:ConnectionError"),
                            ("ha_disconnect","telemetry_unavailable:ConnectionError"),
                            ("modbus_disconnect","telemetry_unavailable:ConnectionError"),
                            ("ha_wrong_off","source_disagreement"),
                            ("thermal_trip","virtual_protection_trip")):
            with self.subTest(kind=kind):
                report=await simulate_recipe(recipe(),horizon_s=12,tick_s=2,faults=(Fault(2,kind),))
                self.assertEqual(report["reason"],expect)
                self.assertFalse(report["completed"])
                self.assertNotIn("enable",[e["event"] for e in report["events"]])

    async def test_fault_validation_and_trace_reproducibility(self):
        with self.assertRaises(ValueError): Fault(-1,"ack_lost")
        with self.assertRaises(ValueError): Fault(2,"arbitrary-physical-command")
        with self.assertRaises(ValueError):
            await simulate_recipe(recipe(),horizon_s=12,tick_s=2,faults=(Fault(3,"ack_lost"),))
        a=await simulate_recipe(recipe(),horizon_s=12,tick_s=2)
        b=await simulate_recipe(recipe(),horizon_s=12,tick_s=2)
        self.assertEqual(report_json(a),report_json(b))
