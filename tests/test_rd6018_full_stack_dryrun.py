"""Behavioral integration matrix over Modbus FC03/FC06 and Native callbacks.

No live ESP, node104, HA, Telegram or hardware access. This is NOT binary ESP
emulation; it executes the production Python port and D084 service against a
deterministic edge model, including intentionally malformed callback evidence.
"""
RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.rd6018_full_stack_dryrun import RDRegisters, VirtualESP, build_port
from application.execution_port import ExecutionPort
from application.operator_recovery_clearance import OperatorRecoveryClearanceService
from application.controller_session_retirement import _ControllerSessionRetirement
from application.session_recovery_guard import SessionRecoveryGuard, RecoveryGuardState
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from runtime.journal.recovery_quarantine import RecoveryQuarantineJournal
from runtime.ui.telegram.recovery_clearance import TelegramRecoveryAuthority
from runtime.safety.runtime_guard import RuntimeSafetyError


class FullStackVirtualTests(unittest.IsolatedAsyncioTestCase):
    async def _callback(self, esp):
        await asyncio.sleep(0.01)
        esp.publish()

    async def _observe(self, esp, port):
        callback = asyncio.create_task(self._callback(esp))
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0.12):
            proof = await port.request_verified_off_evidence()
        await callback
        return proof

    async def test_real_charge_policy_main_programs_virtual_modbus_for_three_chemistries(self):
        from tools.rd6018_virtual_integration import policy_probe
        for chemistry in ("agm", "efb", "ca_ca"):
            with self.subTest(chemistry=chemistry):
                data = policy_probe(chemistry)
                self.assertTrue(data["main_safe_sink_accepted"])
                esp = VirtualESP()
                self.assertTrue(esp.arm_managed())
                target_v = data["main_intent_voltage_v"]
                target_i = dict(data["writes"])["current"]
                self.assertLessEqual(target_v, 15.5)
                self.assertTrue(await esp.set_voltage(target_v))
                self.assertTrue(await esp.set_current(target_i))
                self.assertAlmostEqual(esp.rd.fc03(8)[0] / 100, target_v)
                self.assertAlmostEqual(esp.rd.fc03(9)[0] / 100, target_i)
                self.assertEqual([a for a, _ in esp.rd.writes], [8, 9])
                # The test cap must not silently admit high-voltage MIX.
                self.assertFalse(data["mix_safe_sink_accepted"])
                self.assertGreater(data["mix_policy_voltage_v"], 15.5)

    async def test_edge_lease_trip_cannot_force_physical_off_if_modbus_write_fails(self):
        """Existing ESP watchdog is not independent hardware time-to-OFF."""
        from tools.rd6018_edge_lease_reference import canonical_edge_limits
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.rd.writes.clear()
        esp.rd.fail_writes=True
        # The source safety interval runs after expiry, but no successful
        # FC06 R18 write occurs. An ACK or simulated deadline is not OFF.
        esp.tick(canonical_edge_limits().ttl_s + 20.)
        self.assertTrue(esp.lease_tripped)
        self.assertEqual(esp.rd.fc03(18),(1,))
        self.assertEqual(esp.current_a,1.)
        self.assertEqual(esp.rd.writes,[])
        esp.tick(30.)
        self.assertEqual(esp.rd.fc03(18),(1,))
        self.assertFalse(esp.renew_managed())
        # A later recovered Modbus path can actually deliver OFF, but its
        # success must not retroactively grant a worst-case time limit.
        esp.rd.fail_writes=False
        esp.tick(canonical_edge_limits().retry_s)
        self.assertEqual(esp.rd.fc03(18),(0,))
        self.assertEqual(esp.rd.writes,[(18,0)])
        self.assertTrue(esp.lease_tripped)

    async def test_regular_renewals_do_not_form_a_finite_experiment_deadline(self):
        from tools.rd6018_edge_lease_reference import canonical_edge_limits
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        limits=canonical_edge_limits()
        for _ in range(5):
            esp.tick(limits.ttl_s / 3.)
            self.assertTrue(esp.renew_managed())
            self.assertFalse(esp.lease_tripped)
            self.assertEqual(esp.rd.fc03(18),(1,))
        self.assertGreater(esp.logical_clock,limits.ttl_s)
        self.assertEqual(esp.current_a,1.)

    async def test_managed_off_has_exact_register_write_and_evidence(self):
        esp = VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.commands.clear()
        esp.rd.writes.clear()
        port = build_port(esp)
        proof = await self._observe(esp, port)
        self.assertIsNotNone(proof)
        self.assertEqual(esp.commands, ["OFF"])
        self.assertEqual(esp.rd.writes, [(18, 0)])

    async def test_autonomous_off_clearance_does_not_actuate(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        port = build_port(esp)
        proof = await self._observe(esp, port)
        self.assertIsNotNone(proof, port.last_off_clearance_failure)
        self.assertIn("observed", proof.transaction_id)
        self.assertEqual(esp.commands, [])
        self.assertEqual(esp.rd.writes, [])

    async def test_autonomous_clearance_never_invokes_guard_live_read(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        async def forbidden_guard_read():
            raise AssertionError("guard live read is not a pure Native read")
        esp.get_all_live = forbidden_guard_read
        port = build_port(esp)
        proof = await self._observe(esp, port)
        self.assertIsNotNone(proof, port.last_off_clearance_failure)
        self.assertEqual(esp.commands, [])

    async def test_autonomous_missing_native_current_reader_fails_closed(self):
        class IncompleteOwner:
            async def get_native_physical_autonomous_report(self):
                return True, {"source": "esp_native_api", "native_type": "BinarySensorState",
                              "status": "ok", "age_s": 0,
                              "connection_generation": 1,
                              "subscription_timestamp_monotonic": time.monotonic()}
            async def get_native_physical_output_report(self):
                return 0, {"status": "ok", "source": "esp_native_api",
                           "native_type": "SensorState", "age_s": 0,
                           "subscription_timestamp_monotonic": time.monotonic(),
                           "connection_generation": 1}
            async def turn_off(self):
                raise AssertionError("must not actuate")
        owner = IncompleteOwner()
        app = SimpleNamespace(rd_control_mode_manager=SimpleNamespace(
            edge_autonomous=True, hands_off=True))
        port = ExecutionPort(owner, app=app)
        self.assertIsNone(await port.request_verified_off_evidence())
        self.assertEqual(port.last_off_clearance_failure, "native_current_reader_missing")

    async def test_native_edge_mode_false_or_stale_denies_clearance(self):
        for failure in ("false_mode", "stale", "wrong_generation", "wrong_type"):
            with self.subTest(failure=failure):
                esp = VirtualESP()
                self.assertTrue(esp.enter_autonomous())
                original = esp.get_native_physical_autonomous_report
                async def bad_mode():
                    value, meta = await original()
                    if failure == "false_mode":
                        return False, meta
                    if failure == "stale":
                        return value, {**meta,
                                       "subscription_timestamp_monotonic":
                                           time.monotonic() - 20,
                                       "age_s": 20}
                    if failure == "wrong_generation":
                        return value, {**meta, "connection_generation": 999}
                    return value, {**meta, "native_type": "SensorState"}
                esp.get_native_physical_autonomous_report = bad_mode
                port = build_port(esp)
                with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0.02):
                    self.assertIsNone(await port.request_verified_off_evidence())
                self.assertTrue(port.session_recovery_guard.quarantined)
                self.assertEqual(esp.commands, [])

    async def test_native_edge_mode_missing_denies_without_off(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.get_native_physical_autonomous_report = None
        port = build_port(esp)
        self.assertIsNone(await port.request_verified_off_evidence())
        self.assertEqual(port.last_off_clearance_failure,
                         "native_autonomous_reader_missing")
        self.assertEqual(esp.commands, [])

    async def test_autonomous_on_denies_clearance_and_does_not_actuate(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.keypad_output(True)
        esp.commands.clear()
        esp.rd.writes.clear()
        port = build_port(esp)
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())
        self.assertTrue(port.session_recovery_guard.quarantined)
        self.assertEqual(esp.commands, [])
        self.assertEqual(esp.rd.writes, [])

    async def test_concurrent_keypad_on_between_r18_and_current_rejects(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        port = build_port(esp)
        original = esp.get_native_physical_current_report
        async def race():
            # Physical keypad ON occurs between the two read-only sensors.
            esp.keypad_output(True)
            return await original()
        esp.get_native_physical_current_report = race
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0.05):
            self.assertIsNone(await port.request_verified_off_evidence())
        self.assertTrue(port.session_recovery_guard.quarantined)
        self.assertEqual(esp.commands, [])

    async def test_reconnect_between_r18_and_current_rejects(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        port = build_port(esp)
        original = esp.get_native_physical_current_report
        async def race():
            esp.connect()
            return await original()
        esp.get_native_physical_current_report = race
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())
        self.assertTrue(port.session_recovery_guard.quarantined)
        self.assertEqual(esp.commands, [])

    async def test_autonomous_current_nonzero_denies_even_r18_off(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.current_a = 0.9
        port = build_port(esp)
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())
        self.assertEqual(esp.commands, [])

    async def test_stale_callback_does_not_clear_quarantine(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.last_callback = time.monotonic() - 30
        port = build_port(esp)
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())
        self.assertTrue(port.session_recovery_guard.quarantined)

    async def test_connection_generation_mismatch_denies(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        port = build_port(esp)
        esp.original_current_report = esp.get_native_physical_current_report
        async def mismatched():
            value, meta = await esp.original_current_report()
            return value, {**meta, "connection_generation": meta["connection_generation"] + 1}
        esp.get_native_physical_current_report = mismatched
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())

    async def test_disconnected_native_denies_clearance(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.disconnect()
        port = build_port(esp)
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0):
            self.assertIsNone(await port.request_verified_off_evidence())

    async def test_lease_expiry_off_managed_and_preserves_autonomous(self):
        esp = VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.tick(901)
        self.assertEqual(esp.rd.fc03(18), (0,))
        self.assertTrue(esp.managed, "managed bit persists until OFF-only disarm")
        self.assertTrue(esp.lease_tripped)
        self.assertFalse(esp.renew_managed(), "fresh heartbeat never clears trip")
        other = VirtualESP()
        self.assertTrue(other.enter_autonomous())
        other.keypad_output(True)
        other.tick(901)
        self.assertEqual(other.rd.fc03(18), (1,))

    async def test_reboot_modes_and_r16_trip(self):
        esp = VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.reboot()
        self.assertEqual(esp.rd.fc03(18), (1,),
            "soft ESP reboot does not physically disconnect RD before interval")
        self.assertTrue(esp.managed)
        self.assertTrue(esp.lease_tripped)
        self.assertTrue(esp.boot_quarantine)
        esp.tick(5)  # first modeled local OFF interval, not instantaneous
        self.assertEqual(esp.rd.fc03(18), (0,))
        self.assertFalse(esp.renew_managed())
        auto = VirtualESP()
        self.assertTrue(auto.enter_autonomous())
        auto.keypad_output(True)
        auto.reboot()
        self.assertTrue(auto.autonomous)
        self.assertEqual(auto.rd.fc03(18), (1,))
        # Match canonical rd6018_intrinsic_safety.yaml: R16 1/2 remain
        # observational for ESP software, while R16 3/unknown trip OFF.
        for observable in (1, 2):
            auto.rd.registers[16] = observable
            auto.tick(1)
            self.assertEqual(auto.rd.fc03(18), (1,))
        auto.rd.registers[16] = 3
        auto.tick(3)  # first 5s local intrinsic-safety interval
        self.assertEqual(auto.rd.fc03(18), (0,))

    async def test_virtual_r16_intrinsic_policy_matches_current_firmware_source(self):
        # OVP=1/OCP=2 are observability in the ESP software guard; do not
        # invent physical hardware behavior from the raw status register.
        for code in (1, 2):
            with self.subTest(raw_r16=code):
                esp = VirtualESP()
                self.assertTrue(esp.arm_managed())
                await esp.turn_on()
                esp.rd.registers[16] = code
                esp.tick(1)
                self.assertEqual(esp.rd.fc03(18), (1,))
                self.assertTrue(esp.renew_managed())
        for code in (3, 4):
            with self.subTest(raw_r16=code):
                esp = VirtualESP()
                self.assertTrue(esp.arm_managed())
                await esp.turn_on()
                esp.rd.registers[16] = code
                esp.tick(5)  # intrinsic-safety interval from canonical YAML
                self.assertEqual(esp.rd.fc03(18), (0,))

    async def test_joint_power_cycle_uses_psu_boot_power_not_autonomous_permission(self):
        """No invented ESP-only PSU power: Output initially obeys RD R68."""
        for autonomous in (False, True):
            for boot_power in (0, 1):
                with self.subTest(autonomous=autonomous, boot_power=boot_power):
                    esp = VirtualESP()
                    esp.rd.registers[68] = boot_power
                    if autonomous:
                        self.assertTrue(esp.enter_autonomous())
                        esp.keypad_output(True)
                    else:
                        self.assertTrue(esp.arm_managed())
                        await esp.turn_on()
                    esp.rd.writes.clear()
                    before_generation = esp.generation
                    esp.power_cycle()
                    self.assertEqual(esp.generation,before_generation+1)
                    self.assertTrue(esp.connected)
                    self.assertIsNone(esp.lease_deadline)
                    self.assertIs(esp.managed, not autonomous)
                    self.assertIs(esp.boot_quarantine, not autonomous)
                    self.assertIs(esp.lease_tripped, not autonomous)
                    self.assertEqual(esp.autonomous,autonomous)
                    self.assertEqual(esp.rd.fc03(18),(boot_power,))
                    self.assertEqual(esp.rd.writes,[],
                                     "Power restoration is hardware state, not a fake ESP command")
                    self.assertEqual(esp.current_a,0)
                    if boot_power:
                        self.assertEqual(esp.rd.fc03(18),(1,),
                            "Unsafe Boot Power ON exists before ESP can issue OFF")
                    else:
                        self.assertEqual(esp.rd.fc03(18),(0,))

    async def test_soft_esp_reboot_is_not_shared_input_power_cycle(self):
        esp=VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        esp.keypad_output(True)
        esp.reboot()
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.power_cycle()
        self.assertEqual(esp.rd.fc03(18),(0,))
        self.assertTrue(esp.autonomous)

    async def test_modbus_fault_and_range_are_closed(self):
        rd = RDRegisters(fail_writes=True)
        with self.assertRaises(OSError):
            rd.fc06(18, 1)
        rd.fail_writes = False
        with self.assertRaises(ValueError):
            rd.fc06(16, 0)
        with self.assertRaises(ValueError):
            rd.fc06(18, 2)
        self.assertEqual(rd.fc03(18), (0,))

    async def test_autonomous_recovery_clear_durable_end_to_end(self):
        esp = VirtualESP()
        self.assertTrue(esp.enter_autonomous())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            session = root / "session.json"
            quarantine = root / "incident.json"
            session.write_text(json.dumps({
                "stage": "MAIN",
                "v2_trace_session_id": "S-VIRTUAL",
                "v2_battery_id": "BAT-VIRTUAL",
            }))
            controller = SimpleNamespace(
                STAGE_IDLE="IDLE", STAGE_MAIN="MAIN", STAGE_MIX="MIX",
                current_stage="IDLE",
                _v2_trace_session_id=None, _v2_battery_id=None,
            )
            app = SimpleNamespace(charge_controller=controller)
            controller._v2_trace_session_id = "S-VIRTUAL"
            controller._v2_battery_id = "BAT-VIRTUAL"
            journal = RecoveryQuarantineJournal(quarantine, app)
            journal.persist("D084 simulated persisted restore failure")
            controller._v2_trace_session_id = None
            controller._v2_battery_id = None
            port = build_port(esp)
            authority = TelegramRecoveryAuthority()
            context = authority.issue(user_id=42, chat_id=42,
                                      incident_id=journal.incident_binding()["incident_id"])
            retirement = _ControllerSessionRetirement(app, str(session))
            service = OperatorRecoveryClearanceService(
                execution_port=port, journal=journal, operator_authority=authority,
                session_retirement=retirement,
            )
            task = asyncio.create_task(self._callback(esp))
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S", 0.15):
                result = await service.clear(context)
            await task
            self.assertTrue(result.cleared, result.reason)
            self.assertEqual(esp.commands, [])
            self.assertEqual(esp.rd.writes, [])
            self.assertFalse(port.session_recovery_guard.quarantined)
            self.assertFalse(journal.load().quarantined)
            self.assertEqual(json.loads(session.read_text())["state"], "retired")
