"""Deterministic offline device and real recipe-contract tests; zero physical I/O."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from application.execution_intent.models import SafetyContext
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_existing_session import advance_in_existing_session
from application.recipe_session_lifecycle import RecipeSession
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.virtual_devices import (
    VirtualBattery, VirtualClock, VirtualESPHome, VirtualModbus, VirtualHA, VirtualRD6018, VirtualRecipePort,
)


class VirtualDeviceTests(unittest.IsolatedAsyncioTestCase):
    def test_clock_battery_and_esphome_lease(self):
        clock = VirtualClock()
        rd = VirtualRD6018(battery=VirtualBattery())
        esp = VirtualESPHome(clock, rd)
        before = rd.battery.accepted_ah
        esp.arm_lease()
        rd.advance(3600)
        self.assertGreater(rd.battery.accepted_ah, before)
        self.assertEqual(esp.heartbeat()["output_state_code_v2"], 1)
        clock.advance(900)
        esp.tick()
        self.assertEqual(esp.heartbeat()["output_state_code_v2"], 0)
        self.assertTrue(esp.safety_tripped)
        self.assertFalse(esp.heartbeat()["lease_armed"])

    def test_native_disconnect_and_programming_limits(self):
        clock = VirtualClock()
        rd = VirtualRD6018()
        esp = VirtualESPHome(clock, rd)
        esp.native_connected = False
        with self.assertRaises(ConnectionError):
            esp.heartbeat()
        with self.assertRaises(ValueError):
            rd.set_programming(17.5, 3.0)
        self.assertTrue(rd.output_on)
        with self.assertRaises(ValueError):
            clock.advance(-1)

    def test_native_callback_freeze_expires_without_fresh_evidence(self):
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        esp = VirtualESPHome(clock, rd)
        first = esp.heartbeat()
        self.assertEqual(first["timestamp_s"], 0.0)
        rd.disable()
        esp.callbacks_frozen = True
        clock.advance(10)
        self.assertEqual(esp.heartbeat()["output_state_code_v2"], 1)
        clock.advance(11)
        with self.assertRaisesRegex(TimeoutError, "stale"):
            esp.heartbeat()
        esp.callbacks_frozen = False
        self.assertEqual(esp.heartbeat()["output_state_code_v2"], 0)
        self.assertEqual(esp.heartbeat()["timestamp_s"], 21.0)

    def test_virtual_thermal_trip_and_event_order(self):
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        esp = VirtualESPHome(clock, rd)
        clock.advance(120)
        rd.inject_temperature(44.9)
        self.assertTrue(rd.output_on)
        clock.advance(30)
        rd.inject_temperature(45.0)
        self.assertFalse(rd.output_on)
        self.assertEqual(rd.protection_code, 3)
        self.assertEqual(esp.heartbeat()["protection_code"], 3)
        self.assertEqual([item["event"] for item in rd.trace],
                         ["temperature_sample", "temperature_sample", "thermal_trip", "off"])
        self.assertEqual([item["timestamp_s"] for item in rd.trace], [120, 150, 150, 150])
        with self.assertRaises(RuntimeError):
            rd.enable()
        with self.assertRaises(ValueError):
            rd.inject_temperature(float("nan"))

    def test_modbus_age_and_transport_failure_remain_separate(self):
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        modbus = VirtualModbus(clock, rd)
        self.assertEqual(modbus.poll()["output_state_code_v2"], 1)
        modbus.connected = False
        clock.advance(19)
        self.assertEqual(modbus.last_known()["output_state_code_v2"], 1)
        with self.assertRaises(ConnectionError):
            modbus.poll()
        clock.advance(2)
        with self.assertRaises(TimeoutError):
            modbus.last_known()
        self.assertTrue(rd.output_on)  # Telemetry loss alone is not an OFF command.

    def test_fresh_HA_and_native_output_disagreement_is_detectable(self):
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        ha = VirtualHA(clock, rd)
        esp = VirtualESPHome(clock, rd)
        self.assertTrue(ha.compare_native(esp.heartbeat()) if ha.poll() else False)
        clock.advance(2)
        ha.forced_output_state = 0
        ha.poll()
        self.assertFalse(ha.compare_native(esp.heartbeat()))
        self.assertTrue(rd.output_on)
        ha.frozen = True
        clock.advance(21)
        with self.assertRaises(TimeoutError):
            ha.poll()
        ha.frozen = False
        ha.forced_output_state = None
        self.assertEqual(ha.poll()["output_state_code_v2"], 1)

    def test_exported_event_trace_is_reproducible_json(self):
        import json
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        rd.set_programming(14.7, 2.0)
        clock.advance(5)
        rd.disable()
        text = rd.export_trace_json()
        self.assertEqual(text, rd.export_trace_json())
        payload = json.loads(text)
        self.assertEqual(payload["schema_version"], 1)
        self.assertTrue(payload["synthetic"])
        self.assertEqual([x["timestamp_s"] for x in payload["events"]], [0, 5])
        self.assertEqual([x["event"] for x in payload["events"]], ["set", "off"])

    def test_lease_expiry_records_single_off_event(self):
        clock = VirtualClock()
        rd = VirtualRD6018(clock=clock)
        esp = VirtualESPHome(clock, rd)
        esp.arm_lease()
        clock.advance(900)
        esp.tick()
        esp.tick()
        self.assertEqual([e["event"] for e in rd.trace],
                         ["lease_armed", "lease_expired", "off"])
        self.assertEqual(rd.trace[-1]["timestamp_s"], 900)

    async def test_lost_ack_after_virtual_off_remains_unverified(self):
        from application.execution_intent.models import ExecutionIntent
        from application.recipe_execution_adapter import execute_recipe_action
        from runtime.charge.programs.recipe_dispatch import PendingAction
        rd = VirtualRD6018()
        port = VirtualRecipePort(rd)
        rd.next_ack_lost = True
        receipt = await execute_recipe_action(
            port=port,
            pending=PendingAction("digest", 0, "virtual-off", "off", {}),
            identity=RecipeExecutionIdentity("sim", "trace"),
            safety_context=SafetyContext(),
        )
        self.assertFalse(receipt.verified)
        self.assertFalse(receipt.output_off)
        self.assertFalse(rd.output_on)
        self.assertEqual(rd.events[-1], ("off",))

    async def test_canonical_recipe_full_cycle_via_virtual_port(self):
        recipe = parse_recipe({"id": "virtual-cycle", "version": 1, "steps": [
            {"action": "set", "params": {"voltage_v": 14.6, "current_a": 1.0}, "until": {"after_seconds": 2}},
            {"action": "off", "params": {}, "until": {"after_seconds": 2}},
            {"action": "wait", "params": {}, "until": {"after_seconds": 2}},
            {"action": "set", "params": {"voltage_v": 14.7, "current_a": 1.0}, "until": {"after_seconds": 2}},
        ]}, max_voltage_v=15.5, max_current_a=7.2)
        session = RecipeSession(recipe, RecipeExecutionIdentity("virtual-session", "trace"))
        rd = VirtualRD6018()
        port = VirtualRecipePort(rd)
        clock = VirtualClock()
        host = SimpleNamespace(OVP_OFFSET=0.1, OCP_OFFSET=0.1, _cap_current=lambda x: x)
        with tempfile.TemporaryDirectory() as root:
            for second in (0, 2, 4, 6, 8):
                clock.advance(second - clock.seconds)
                readings = rd.measurements()
                session, receipt = await advance_in_existing_session(
                    session, host=host, port=port, now_s=clock.seconds,
                    measurements={"voltage": readings["voltage"], "current": readings["current"]},
                    safety_context=SafetyContext(), voltage_ceiling_v=15.5,
                    state_path=Path(root) / "state.json",
                )
                self.assertTrue(receipt.verified)
            self.assertTrue(session.state.completed)
            self.assertEqual([event[0] for event in rd.events], ["set", "off", "set", "enable", "off"])
            self.assertFalse(rd.output_on)
            self.assertEqual(rd.protection_code, 0)


if __name__ == "__main__":
    unittest.main()
