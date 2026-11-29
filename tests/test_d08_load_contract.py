"""D08 A5: optional-load contract only; synthetic data, no physical I/O."""
from dataclasses import replace
import unittest

from runtime.output.bridge.snapshot import HardwareSnapshot
from runtime.physical.transports.load_contract import (
    DischargeRequest, LoadCapabilities, LoadObservation, load_start_problem,
    load_running_problem, source_start_problem,
)
from tools.rd6018_virtual_load import VirtualLoadProvider


class LoadContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Arbitrary synthetic fixture, NOT an approved BW600 or battery profile.
        self.cap = LoadCapabilities("fake", "virtual", "test", True, True, True,
                                    True, True, True, True, 5, 100, 8, 15)
        self.req = DischargeRequest(2, 10, 100, 1, 15)
        self.off = LoadObservation("fake", "fixture", 100, False, 0, 12, 25,
                                   10, 0, 0, True)
        self.rd = HardwareSnapshot(100, "connected", False, 0, 0)
        self.provider = VirtualLoadProvider(self.cap, self.off)

    def start(self, **kw):
        args = dict(capability=self.cap, load=self.off, source=self.rd,
                    source_off_verified=True, source_session_active=False,
                    electrical_qualification=True, now_s=100,
                    maximum_age_s=5, off_current_tolerance_a=0.01)
        args.update(kw)
        return load_start_problem(self.req, **args)

    def running(self, **kw):
        prev = replace(self.off, running=True, current_a=2, off_verified=False)
        sample = replace(prev, timestamp_s=102, delivered_ah=.001, delivered_wh=.02)
        args = dict(capability=self.cap, previous=prev, current=sample,
                    started_at_s=100, initial_ah=0, initial_wh=0, now_s=102,
                    maximum_age_s=5, source=replace(self.rd, timestamp=102),
                    source_off_verified=True, sensors_agree=True,
                    safety_ok=True, cutoff_tolerance_v=.01,
                    off_current_tolerance_a=.01, current_tolerance_a=.01)
        args.update(kw)
        if "source" not in kw:
            args["source"] = replace(self.rd, timestamp=args["now_s"])
        return load_running_problem(self.req, **args)

    async def test_absent_incompatible_and_rd_only(self):
        self.assertIsNone(self.start())
        self.assertEqual(self.start(capability=None), "load_unavailable")
        self.assertEqual(self.start(capability=replace(self.cap, cc=False)),
                         "load_capability_incomplete")
        self.assertEqual(self.start(electrical_qualification=False),
                         "physical_qualification_unknown")
        self.provider.connected = False
        self.assertIsNone(await self.provider.discover())
        with self.assertRaises(ConnectionError):
            await self.provider.read_snapshot()
        # No change to the RD-only composition/ExecutionPort, no provider required.

    def test_optional_load_source_start(self):
        base = dict(load_expected=False, load=None, electrical_qualification=False,
                    discharge_requested=False, now_s=100,
                    maximum_age_s=5, off_current_tolerance_a=.01)
        self.assertIsNone(source_start_problem(**base))
        self.assertEqual(source_start_problem(**{**base, "discharge_requested": True}),
                         "conflicting_power_request")
        present = {**base, "load_expected": True, "electrical_qualification": True,
                   "load": self.off}
        self.assertIsNone(source_start_problem(**present))
        self.assertEqual(source_start_problem(**{**present, "load": None}),
                         "load_off_unverified")
        self.assertEqual(source_start_problem(**{**present, "load": replace(self.off, running=True)}),
                         "load_off_unverified")
        self.assertEqual(source_start_problem(**{**present, "load": replace(self.off, off_verified=False)}),
                         "load_off_unverified")

    def test_no_simultaneous_output_and_no_ack_as_off(self):
        self.assertEqual(self.start(source_session_active=True), "source_not_released")
        self.assertEqual(self.start(source_off_verified=False), "source_not_released")
        self.assertEqual(self.start(source=replace(self.rd, output_state=True)),
                         "source_off_unverified")
        self.assertEqual(self.start(load=replace(self.off, off_verified=False)),
                         "load_off_unverified")
        self.assertEqual(self.start(load=replace(self.off, current_a=1)),
                         "load_off_unverified")
        self.assertEqual(self.start(load=replace(self.off, running=None)),
                         "load_off_unverified")
        self.assertEqual(self.start(load=replace(self.off, timestamp_s=90)),
                         "load_data_invalid")
        self.assertEqual(self.start(load=replace(self.off, kelvin_v=9)),
                         "load_envelope_exceeded")

    def test_cutoff_and_limits_are_not_completed_capacity(self):
        self.assertIsNone(self.running())
        sample = replace(self.off, running=True, timestamp_s=102, current_a=2,
                         off_verified=False, kelvin_v=10)
        self.assertEqual(self.running(current=sample), "cutoff_reached")
        self.assertEqual(self.running(current=replace(sample, current_a=3)), "safety_stop")
        self.assertEqual(self.running(current=replace(sample, kelvin_v=12, delivered_ah=1)),
                         "limit_stop")
        self.assertEqual(self.running(current=replace(sample, kelvin_v=12, actual_cutoff_v=9)),
                         "cutoff_readback_mismatch")

    def test_missing_stale_counter_and_sensor_conflict(self):
        sample = replace(self.off, running=True, current_a=2, timestamp_s=102,
                         off_verified=False)
        self.assertEqual(self.running(current=replace(sample, delivered_wh=None)), "data_invalid")
        self.assertEqual(self.running(current=replace(sample, timestamp_s=110), now_s=110),
                         "data_invalid")
        self.assertEqual(self.running(current=replace(sample, delivered_ah=-1)), "data_invalid")
        self.assertEqual(self.running(sensors_agree=False), "sensor_disagreement")
        self.assertEqual(self.running(source_off_verified=False), "safety_stop")
        self.assertEqual(self.running(safety_ok=False), "safety_stop")
        self.assertEqual(self.running(source=replace(self.rd, connection_state="disconnected")),
                         "safety_stop")
        self.assertEqual(self.running(current=replace(sample, current_a=3)), "safety_stop")
        self.assertEqual(self.running(current=replace(sample, current_a=1)), "cc_not_established")

    async def test_virtual_provider_injects_not_commands(self):
        self.assertEqual(await self.provider.discover(), self.cap)
        self.provider.inject(temperature_c=30, timestamp_s=103)
        self.assertEqual((await self.provider.read_snapshot()).temperature_c, 30)
        with self.assertRaises(ValueError):
            DischargeRequest(2, 10, float("nan"), 1, 1)


if __name__ == "__main__":
    unittest.main()
