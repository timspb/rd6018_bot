"""Paired virtual RD/ESP + BW600/XH candidate -> Q functional report.

Synthetic only. Full stack here runs the real Python ExecutionPort + D18
sample reducer, but not the ESP8266 binary, real FX firmware or XH circuit.
"""
from __future__ import annotations

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
import struct

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport, admit_discharge_sample,
)
from runtime.discharge.cdc_interlock import OutputState,ChargePath,Request
from runtime.discharge.offline_monitor import DischargeAttempt,observe_discharge
from runtime.discharge.stop_policy import Reason
from runtime.discharge.capacity_evidence import (
    reviewed_discharge_capacity,CapacityEvidenceStatus,
)
from tests.test_d18_discharge_offline import program
from tests.test_d18_capacity_functional_evidence import review
from tests.test_d19_bw600_observer_and_interlock import (
    witness,usb_live,usb_settings,wifi_live,wifi_settings,
)
from tests.test_d19_bw600_paired_virtual_execution import FakePairedRig


def candidate(reader, v):
    if reader.transport is CandidateTransport.USB:
        frame=bytearray(usb_live())
        struct.pack_into("<I",frame,8,int(v*1000))
        return reader.parse(bytes(frame),usb_settings())
    live=wifi_live()
    live["101"]=int(v*100)
    return reader.parse(live,wifi_settings())


class PairedDischargeCapacityDryRun(IsolatedAsyncioTestCase):
    async def test_complete_reviewer_capacities_both_candidate_transports(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                rig=FakePairedRig(transport)
                # Full Qout requires an independently completed standard
                # charging preparation *before* CC load: not unknown SOC.
                self.assertTrue(await rig.fake_mode_change())
                self.assertEqual(await rig.step("CHARGE"),Request.CLOSE_PATH)
                rig.observe_path()
                self.assertEqual(await rig.step("CHARGE"),Request.RD_ON)
                self.assertEqual(rig.esp.rd.fc03(18)[0],1)
                self.assertEqual(await rig.step("DISCHARGE"),Request.RD_OFF)
                self.assertEqual(rig.esp.rd.fc03(18)[0],0)
                # Independently qualified synthetic postcharge REST is
                # represented by the typed D18 review, not inferred from OFF.
                self.assertEqual(await rig.step("DISCHARGE"),Request.OPEN_PATH)
                rig.observe_path()
                self.assertEqual(await rig.step("DISCHARGE"),Request.BW_ON)
                self.assertIs(rig.bw,OutputState.ON)
                self.assertEqual(rig.esp.rd.fc03(18)[0],0)
                attempt=DischargeAttempt("synthetic:fx-cycle",program(),0.)
                previous=None
                tick=None
                for n,(t,v) in enumerate(((0,12.6),(10,12.0),(20,10.8))):
                    external=replace(
                        witness(time_s=t,seq=n,device="fake:fx"),
                        independent_kelvin_v=v,
                        actual_adc_conversion_reference=f"fake:physical-adc:{n}")
                    wire=candidate(rig.reader,v)
                    sample=admit_discharge_sample(
                        wire,external,attempt.program,
                        previous_witness=previous)
                    self.assertIsNotNone(sample)
                    tick=observe_discharge(attempt,sample)
                    attempt=tick.attempt
                    previous=external
                self.assertIs(tick.decision.reason,Reason.ENDPOINT)
                self.assertTrue(tick.decision.request_off)
                self.assertIs(rig.bw,OutputState.ON) # STOP is not OFF!
                # Software endpoint is unconfirmed until the paired OFF path.
                denied=reviewed_discharge_capacity(tick,review(
                    tick,independent_physical_load_off=False))
                self.assertIs(denied.status,CapacityEvidenceStatus.INCOMPLETE)
                self.assertIs(await rig.step("REST"),Request.BW_OFF)
                rig.observe_path()
                self.assertIs(await rig.step("REST"),Request.WAIT)
                facts=await rig.facts()
                self.assertIs(facts.bw,OutputState.OFF)
                self.assertIs(facts.rd,OutputState.OFF)
                self.assertIs(facts.path,ChargePath.OPEN)
                self.assertIs(facts.nonconducting,True)
                # Independent physical qualified flags are synthetic fixture
                # assertions, NOT derived from software RUN/OFF receipts.
                outcome=reviewed_discharge_capacity(tick,review(tick))
                self.assertIs(outcome.status,CapacityEvidenceStatus.QUALIFIED)
                self.assertAlmostEqual(outcome.measurement.value,
                                       tick.attempt.observed_ah)
                self.assertFalse(outcome.metadata()["physical_output_authority"])
                self.assertNotIn("set_voltage",outcome.metadata())

    async def test_unknown_initial_soc_load_is_residual_charge_not_capacity(self):
        from runtime.discharge.program import DischargeProgram
        from tests.test_d18_discharge_offline import sample
        from runtime.discharge.stop_policy import Result
        p=program(DischargeProgram.RESIDUAL_CHARGE)
        attempt=DischargeAttempt("synthetic:unknown-soc",p,0.)
        tick=None
        for t,v in ((0.,12.6),(10.,12.0),(20.,10.8)):
            tick=observe_discharge(attempt,sample(t,v,3.))
            attempt=tick.attempt
        self.assertIs(tick.decision.reason,Reason.ENDPOINT)
        self.assertIs(tick.decision.result,Result.PARTIAL)
        self.assertIs(reviewed_discharge_capacity(tick,review(tick)).status,
                      CapacityEvidenceStatus.NOT_CAPACITY)

    async def test_lost_external_adc_or_protocol_switch_never_exports_capacity(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                rig=FakePairedRig(transport)
                p=program()
                first_w=replace(witness(device="fake:fx"),independent_kelvin_v=12.6)
                first_sample=admit_discharge_sample(
                    candidate(rig.reader,12.6),first_w,p,previous_witness=None)
                attempt=observe_discharge(
                    DischargeAttempt("synthetic:fx-cycle",p,0.),
                    first_sample).attempt
                bad_w=replace(first_w,monotonic_s=10.,sequence=1,
                              fresh_adc_conversion_proven=False)
                missing=admit_discharge_sample(
                    candidate(rig.reader,12.0),bad_w,p,
                    previous_witness=first_w)
                self.assertIsNone(missing)
                failed=observe_discharge(attempt,missing)
                self.assertIs(failed.decision.reason,Reason.DATA)
                outcome=reviewed_discharge_capacity(
                    failed,review(failed))
                self.assertIs(outcome.status,CapacityEvidenceStatus.INCOMPLETE)


if __name__=="__main__":
    import unittest
    unittest.main()
