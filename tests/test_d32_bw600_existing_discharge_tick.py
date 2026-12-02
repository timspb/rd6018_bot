"""End-to-end actual D18 reducer via USB/WiFi BW candidate + independent witness.

Frames, hardware truths and reviewed capacity preparation are all synthetic.
"""
from __future__ import annotations

from dataclasses import replace
import unittest

from application.bw600_existing_discharge_tick import (
    advance_existing_bw600_discharge,
)
from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport,
)
from runtime.discharge.offline_monitor import DischargeAttempt
from runtime.discharge.stop_policy import Reason
from runtime.discharge.program import DischargeProgram
from runtime.discharge.capacity_evidence import (
    CapacityEvidenceStatus, reviewed_discharge_capacity,
)
from tests.test_d18_discharge_offline import program
from tests.test_d18_capacity_functional_evidence import review
from tests.test_d19_bw600_observer_and_interlock import witness


class OriginalDischargeFromWireTests(unittest.TestCase):
    def execute(self, transport, mode=DischargeProgram.CAPACITY):
        reader=BW600CandidateReader(transport,"synthetic:fx001")
        attempt=DischargeAttempt("synthetic:cc-attempt",program(mode),0.)
        previous=None
        tick=None
        for seq,(when,voltage) in enumerate(((0.,12.6),(10.,12.0),(20.,10.8))):
            external=replace(
                witness(time_s=when,seq=seq),
                independent_kelvin_v=voltage,
                actual_adc_conversion_reference=f"synthetic:ADC:{seq}",
            )
            tick=advance_existing_bw600_discharge(
                attempt,reader=reader,
                wire_live=self._wire(transport,voltage),
                wire_settings=self._settings(transport),physical=external,
                previous_physical=previous,
            )
            attempt=tick.attempt
            previous=external
        return tick,reader,previous

    @staticmethod
    def _wire(transport,voltage):
        import struct
        from tests.test_d19_bw600_observer_and_interlock import usb_live,wifi_live
        if transport is CandidateTransport.USB:
            b=bytearray(usb_live())
            struct.pack_into("<I",b,8,int(voltage*1000))
            return bytes(b)
        w=wifi_live()
        w["101"]=int(voltage*100)
        return w

    @staticmethod
    def _settings(transport):
        from tests.test_d19_bw600_observer_and_interlock import (
            usb_settings,wifi_settings,
        )
        return usb_settings() if transport is CandidateTransport.USB else wifi_settings()

    def test_exact_cc_endpoint_accumulates_qout_wout_for_both_protocols(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                tick,reader,previous=self.execute(transport)
                self.assertIs(tick.decision.reason,Reason.ENDPOINT)
                self.assertTrue(tick.decision.request_off)
                self.assertAlmostEqual(tick.attempt.observed_ah,3.*20/3600)
                self.assertGreater(tick.attempt.observed_wh,0)
                self.assertEqual(tick.attempt.sample_count,3)
                # The endpoint requires the independent physical load OFF,
                # not the reducer's STOP request or a stale BW RUN flag.
                self.assertIs(reviewed_discharge_capacity(
                    tick,review(tick,independent_physical_load_off=False)
                ).status,CapacityEvidenceStatus.INCOMPLETE)
                self.assertIs(reviewed_discharge_capacity(
                    tick,review(tick)
                ).status,CapacityEvidenceStatus.QUALIFIED)
                latched=advance_existing_bw600_discharge(
                    tick.attempt,reader=reader,
                    wire_live=self._wire(transport,10.5),
                    wire_settings=self._settings(transport),
                    physical=replace(previous,monotonic_s=30.,sequence=9),
                    previous_physical=previous,
                )
                self.assertEqual(latched.decision,tick.decision)
                self.assertEqual(latched.attempt.observed_ah,tick.attempt.observed_ah)
                self.assertEqual(latched.attempt.observed_wh,tick.attempt.observed_wh)

    def test_unknown_soc_is_partial_residual_not_full_capacity(self):
        for transport in CandidateTransport:
            tick,_,_=self.execute(transport,DischargeProgram.RESIDUAL_CHARGE)
            self.assertIs(tick.decision.reason,Reason.ENDPOINT)
            self.assertIs(reviewed_discharge_capacity(
                tick,review(tick)).status,CapacityEvidenceStatus.NOT_CAPACITY)

    def test_missing_external_proof_stops_and_never_resumes(self):
        reader=BW600CandidateReader(CandidateTransport.WIFI,"synthetic:fx001")
        attempt=DischargeAttempt("synthetic:cc",program(),0.)
        no_witness=advance_existing_bw600_discharge(
            attempt,reader=reader,wire_live=self._wire(reader.transport,12.6),
            wire_settings=self._settings(reader.transport),
            physical=None,previous_physical=None)
        self.assertIs(no_witness.decision.reason,Reason.DATA)
        self.assertTrue(no_witness.decision.request_off)
        self.assertIsNone(no_witness.attempt.last_sample)
        after=advance_existing_bw600_discharge(
            no_witness.attempt,reader=reader,
            wire_live=self._wire(reader.transport,12.6),
            wire_settings=self._settings(reader.transport),
            physical=witness(),previous_physical=None)
        self.assertEqual(after.decision,no_witness.decision)
        self.assertEqual(after.attempt.observed_ah,0.)

    def test_replayed_or_malformed_wire_stops_existing_attempt_without_adding_ah(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                reader=BW600CandidateReader(transport,"synthetic:fx001")
                attempt=DischargeAttempt("synthetic:cc",program(),0.)
                valid=witness()
                first=advance_existing_bw600_discharge(
                    attempt,reader=reader,wire_live=self._wire(transport,12.6),
                    wire_settings=self._settings(transport),
                    physical=valid,previous_physical=None)
                self.assertIs(first.decision.reason,Reason.CONTINUE)
                replay=advance_existing_bw600_discharge(
                    first.attempt,reader=reader,
                    wire_live=self._wire(transport,12.0),
                    wire_settings=self._settings(transport),
                    physical=valid,previous_physical=valid)
                self.assertIs(replay.decision.reason,Reason.DATA)
                self.assertEqual(replay.attempt.observed_ah,0.)
                self.assertTrue(replay.decision.request_off)

                broken=advance_existing_bw600_discharge(
                    first.attempt,reader=reader,wire_live=b"bad",
                    wire_settings=self._settings(transport),
                    physical=replace(valid,monotonic_s=10.,sequence=1,
                                     actual_adc_conversion_reference="new:adc"),
                    previous_physical=valid)
                self.assertIs(broken.decision.reason,Reason.DATA)
                self.assertEqual(broken.attempt.observed_wh,0.)

    def test_cancel_with_valid_actual_sample_has_distinct_stop_reason(self):
        reader=BW600CandidateReader(CandidateTransport.USB,"synthetic:fx001")
        attempt=DischargeAttempt("synthetic:cc",program(),0.)
        tick=advance_existing_bw600_discharge(
            attempt,reader=reader,wire_live=self._wire(reader.transport,12.6),
            wire_settings=self._settings(reader.transport),
            physical=witness(),previous_physical=None,cancel=True)
        self.assertIs(tick.decision.reason,Reason.CANCEL)
        self.assertTrue(tick.decision.request_off)


if __name__=="__main__":
    unittest.main()
