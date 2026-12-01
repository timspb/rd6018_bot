"""D32/A6 source-derived ESP lease contract parity, no physical hardware.

The pure test model reads numeric timing from the same ESPHome YAML that the
firmware build consumes. This is NOT ESP8266 binary emulation, real Modbus
proof, or independent safety certification. Values injected here are fake.
"""
import unittest
from dataclasses import replace
from pathlib import Path

from tools.rd6018_edge_lease_reference import (
    EdgeLeaseEvidence, canonical_edge_limits, lease_interval, on_firmware_boot,
)
from tools.rd6018_full_stack_dryrun import VirtualESP


def facts(**changes):
    return replace(EdgeLeaseEvidence(
        now_s=100.,managed_persisted=True,
        autonomous_persisted=False,tripped_latch=False,
        boot_quarantine=False,renewed_until_s=900.,
        modbus_age_s=0.,output_readback_age_s=0.,
        output_off_readback=False), **changes)


class EdgeSourceContractTests(unittest.TestCase):
    def test_exact_firmware_source_has_only_one_lease_timeout_and_interval(self):
        policy=canonical_edge_limits()
        self.assertEqual(policy.ttl_s,900.)
        self.assertEqual(policy.control_stale_s,20.)
        self.assertEqual(policy.retry_s,5.)
        content=Path("esphome/packages/rd6018_safety_lease.yaml").read_text("utf8")
        self.assertIn("if (conflict)",content)
        self.assertIn("id(rd6018_safety_lease_tripped) = true;",content)
        self.assertIn("switch.turn_off: rd6018_output_public",content)
        self.assertIn("if (telemetry_fresh && output_fresh && !id(rd6018_safety_output_on_readback))",content)

    def test_boot_defaults_and_persisted_owner_matrix(self):
        self.assertEqual(on_firmware_boot(managed_persisted=False,autonomous_persisted=False),(True,False))
        self.assertEqual(on_firmware_boot(managed_persisted=True,autonomous_persisted=False),(True,True))
        self.assertEqual(on_firmware_boot(managed_persisted=False,autonomous_persisted=True),(False,False))
        self.assertEqual(on_firmware_boot(managed_persisted=True,autonomous_persisted=True),(True,True))

    def test_stale_managed_telemetry_and_output_are_separate(self):
        for key in ("modbus_age_s","output_readback_age_s"):
            with self.subTest(channel=key):
                out=lease_interval(facts(**{key:21.}))
                self.assertTrue(out.tripped)
                self.assertTrue(out.request_off)
                self.assertFalse(out.quarantine)

    def test_stale_signal_after_trip_recovery_cannot_clear_managed_trip(self):
        tripped=lease_interval(facts(output_readback_age_s=21.))
        later=lease_interval(facts(now_s=105.,tripped_latch=tripped.tripped,
                                   modbus_age_s=0.,output_readback_age_s=0.,
                                   output_off_readback=True))
        self.assertTrue(later.tripped)
        self.assertTrue(later.request_off)

    def test_exact_deadline_boundary_is_tripped(self):
        self.assertFalse(lease_interval(facts(now_s=899.)).tripped)
        at=lease_interval(facts(now_s=900.))
        self.assertTrue(at.tripped)
        self.assertTrue(at.request_off)

    def test_quarantine_clears_only_after_fresh_direct_off_proof(self):
        unknown=lease_interval(facts(boot_quarantine=True,
                                     renewed_until_s=None,
                                     output_readback_age_s=float("inf"),
                                     output_off_readback=True))
        self.assertTrue(unknown.quarantine)
        self.assertTrue(unknown.tripped)
        self.assertTrue(unknown.request_off)
        good=lease_interval(facts(boot_quarantine=True,
                                  renewed_until_s=None,
                                  output_off_readback=True))
        self.assertFalse(good.quarantine)
        self.assertTrue(good.tripped)
        self.assertTrue(good.request_off)

    def test_autonomous_boot_does_not_inherit_managed_trip(self):
        candidate=lease_interval(facts(managed_persisted=False,
                                       autonomous_persisted=True,
                                       tripped_latch=False,
                                       boot_quarantine=False,
                                       renewed_until_s=None))
        self.assertFalse(candidate.tripped)
        self.assertFalse(candidate.quarantine)
        self.assertFalse(candidate.request_off)

    def test_conflicting_persisted_authorities_force_quarantine(self):
        answer=lease_interval(facts(autonomous_persisted=True))
        self.assertTrue(answer.tripped)
        self.assertTrue(answer.quarantine)
        self.assertTrue(answer.request_off)


class VirtualESPEdgeParityTests(unittest.IsolatedAsyncioTestCase):
    async def test_managed_trip_persists_through_fresh_readback_until_off_disarm(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.output_age_s=21.
        esp.tick(5.)
        self.assertTrue(esp.managed)
        self.assertTrue(esp.lease_tripped)
        self.assertEqual(esp.rd.fc03(18), (0,))
        self.assertFalse(esp.renew_managed())
        esp.publish_control_readback()
        esp.tick(5.)
        self.assertTrue(esp.lease_tripped)
        self.assertTrue(esp.disarm_managed())
        self.assertFalse(esp.managed)
        self.assertFalse(esp.lease_tripped)
        self.assertTrue(esp.arm_managed())

    async def test_soft_reboot_does_not_grant_instantaneous_off(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.reboot()
        self.assertTrue(esp.managed)
        self.assertTrue(esp.boot_quarantine)
        self.assertTrue(esp.lease_tripped)
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.tick(4.)
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.tick(1.)
        self.assertEqual(esp.rd.fc03(18),(0,))
        self.assertFalse(esp.disarm_managed())
        esp.publish_control_readback()
        self.assertTrue(esp.disarm_managed())

    async def test_boot_off_does_not_clear_quarantine_from_old_readback(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        esp.rd.registers[68]=0
        esp.power_cycle()
        self.assertTrue(esp.boot_quarantine)
        esp.tick(5.)
        self.assertTrue(esp.boot_quarantine)
        esp.publish_control_readback()
        esp.tick(5.)
        self.assertFalse(esp.boot_quarantine)
        self.assertTrue(esp.lease_tripped)
        self.assertFalse(esp.renew_managed())

    async def test_intrinsic_opp_does_not_trip_before_local_periodic_tick(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.rd.registers[16]=3
        esp.tick(4.)
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.tick(1.)
        self.assertEqual(esp.rd.fc03(18),(0,))

    async def test_local_off_write_failure_keeps_trip_latched(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        esp.output_age_s=21.
        esp.rd.fail_writes=True
        # Firmware periodic safety tick catches local OFF write failure,
        # retains the trip, and retries on a later 5s interval. The test
        # must not expect the internal Modbus exception to escape the loop.
        esp.tick(5.)
        self.assertTrue(esp.lease_tripped)
        self.assertEqual(esp.rd.fc03(18),(1,))
        esp.rd.fail_writes=False
        esp.tick(5.)
        self.assertEqual(esp.rd.fc03(18),(0,))
        self.assertFalse(esp.renew_managed())


    async def test_reconnect_is_not_a_native_sensor_callback(self):
        esp=VirtualESP()
        old_generation=esp.generation
        old_callback_generation=esp.callback_generation
        self.assertEqual(old_callback_generation,old_generation)
        esp.connect()
        self.assertEqual(esp.generation,old_generation+1)
        self.assertEqual(esp.callback_generation,old_callback_generation)
        value,meta=await esp.get_native_physical_output_report()
        self.assertNotEqual(meta["connection_generation"],esp.generation)
        esp.publish_control_readback()
        value,meta=await esp.get_native_physical_output_report()
        self.assertEqual(meta["connection_generation"],esp.generation)

    async def test_periodic_tick_is_not_a_new_native_sample(self):
        esp=VirtualESP()
        initial=esp.last_callback
        initial_generation=esp.callback_generation
        self.assertTrue(esp.arm_managed())
        acquired=esp.last_callback
        esp.tick(5.)
        self.assertEqual(esp.last_callback,acquired)
        self.assertEqual(esp.callback_generation,initial_generation)
        esp.publish_control_readback()
        self.assertGreaterEqual(esp.last_callback,acquired)

    async def test_reboot_does_not_produce_fresh_native_or_modbus_evidence(self):
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        await esp.turn_on()
        old_generation=esp.callback_generation
        esp.reboot()
        self.assertNotEqual(esp.callback_generation,esp.generation)
        self.assertEqual(esp.callback_generation,old_generation)
        self.assertFalse(esp.renew_managed())
        self.assertFalse(esp.disarm_managed())
        esp.tick(5.)
        self.assertEqual(esp.rd.fc03(18),(0,))
        self.assertNotEqual(esp.callback_generation,esp.generation)
        esp.publish_control_readback()
        self.assertEqual(esp.callback_generation,esp.generation)


class EdgeMalformedEvidenceTests(unittest.TestCase):
    def test_unknown_or_nonfinite_time_cannot_be_treated_as_fresh(self):
        for bad in (float("nan"),float("inf"),-1.,True):
            with self.subTest(now_s=bad), self.assertRaises(ValueError):
                lease_interval(facts(now_s=bad))
            with self.subTest(renewed_until_s=bad), self.assertRaises(ValueError):
                lease_interval(facts(renewed_until_s=bad))

    def test_unknown_physical_readback_cannot_clear_quarantine(self):
        with self.assertRaises(ValueError):
            lease_interval(facts(output_off_readback=None))
        with self.assertRaises(ValueError):
            lease_interval(facts(output_off_readback=1))

    def test_invalid_persisted_owner_bit_is_not_guessed(self):
        with self.assertRaises(ValueError):
            on_firmware_boot(managed_persisted=None, autonomous_persisted=False)
        with self.assertRaises(ValueError):
            on_firmware_boot(managed_persisted=True, autonomous_persisted="yes")
