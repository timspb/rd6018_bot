"""D19-D26 read-only BW600-FX candidate / XH-CDC interlock tests.

ALL wire frames, qualified witnesses, switches and electrical measurements
below are synthetic. These do not establish hardware FX firmware compatibility,
local cutoff/off latency, real contacts, CDC pinout or production admission.
"""
from __future__ import annotations

import asyncio
import struct
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport, ExternalWitness,
    admit_discharge_sample, _EXTERNAL_REQUIRED,
)
from runtime.discharge.cdc_interlock import (
    ChargePath, OutputState, Request, InterlockFacts, PathEvidence,
    applicable_path, propose_next, qualified_terminal_path_loss,
)
from runtime.discharge.offline_monitor import (
    DischargeAttempt, observe_discharge, finalize_observed_discharge,
)
from runtime.discharge.stop_policy import Reason, Result
from tests.test_d18_discharge_offline import program


def usb_frame(kind):
    b = bytearray(64)
    b[:4] = bytes((0xaa, 5, 1, kind))
    b[-2:] = bytes((0xee, 0xff))
    return b


def usb_live(*, negative=True, running=True):
    b = usb_frame(5)
    for offset, value in (
        (8, 12600), (12, 3000), (16, 37800), (24, 12345),
        (28, 1230000), (32, 30000), (36, 25000), (40, 40000),
    ):
        struct.pack_into("<I", b, offset, value)
    b[52] = 1 if running else 0
    b[60] = 128 if negative else 0
    return bytes(b)


def usb_settings():
    b = usb_frame(3)
    struct.pack_into(">11f", b, 4, 3.0, 1.0, 1.0, 1.0,
                     10.8, 15.0, 0.3, 5.0, 80.0, 40.0, 70.0)
    b[48] = 0
    b[53] = 24
    b[54] = 0
    return bytes(b)


def wifi_live():
    return {
        "101": 1260, "102": 3000, "103": 3780,
        "104": True, "105": 1230, "106": 1234,
        "113": 300, "114": 400, "118": 250,
    }


def wifi_settings():
    return {
        "108": "CC", "109": 300, "112": 1080,
        "110": 2400, "117": 40, "121": 70,
    }


def witness(*, time_s=0., epoch="fx:epoch1", seq=0,
            adc=None, device="synthetic:fx001", **flags):
    kwargs = {name: True for name in _EXTERNAL_REQUIRED}
    kwargs.update(flags)
    return ExternalWitness(
        monotonic_s=time_s, epoch=epoch, sequence=seq,
        actual_adc_conversion_reference=adc or ("external_adc:" + str(seq)),
        verified_device_reference=device,
        independent_kelvin_v=12.6,
        independent_load_current_a=3.0,
        battery_temperature_c=25.,
        load_temperature_c=40.,
        voltage_agreement_limit_v=.05,
        current_agreement_limit_a=.05,
        setpoint_agreement_limit=.01,
        cutoff_agreement_limit_v=.01,
        **kwargs,
    )


class BW600WireCandidateTests(unittest.TestCase):
    def test_usb_candidate_decodes_wire_without_claiming_any_physical_proof(self):
        reader = BW600CandidateReader(
            CandidateTransport.USB, "synthetic:fx001")
        candidate = reader.parse(usb_live(), usb_settings())
        self.assertEqual(candidate.observation.voltage_v, 12.6)
        self.assertEqual(candidate.observation.signed_current_a, -3.)
        self.assertEqual(candidate.settings.target, 3.)
        self.assertTrue(candidate.observation.running)
        report = candidate.describe()
        self.assertEqual(report["status"], "UNQUALIFIED_FX_CANDIDATE")
        self.assertFalse(report["physical_load_on_proven"])
        self.assertFalse(report["physical_load_off_proven"])
        self.assertFalse(report["xh_nonconduction_proven"])
        self.assertFalse(report["actual_adc_conversion_proven"])
        self.assertFalse(report["actuator_authority"])

    def test_wifi_run_true_magnitude_never_establishes_direction(self):
        candidate = BW600CandidateReader(
            CandidateTransport.WIFI, "synthetic:fx001"
        ).parse(wifi_live(), wifi_settings())
        self.assertIsNone(candidate.observation.signed_current_a)
        self.assertFalse(candidate.observation.direction_known)
        self.assertFalse(candidate.describe()["physical_load_on_proven"])
        # An absent or malformed DP is not filled in from older cached values.
        incomplete = BW600CandidateReader(
            CandidateTransport.WIFI, "synthetic:fx001"
        ).parse({"101": 1260, "104": True}, {"108": "CC"})
        self.assertIsNone(incomplete.observation.signed_current_a)
        self.assertIsNone(incomplete.observation.power_w)
        self.assertIsNone(incomplete.settings.target)
        invalid = BW600CandidateReader(
            CandidateTransport.WIFI, "synthetic:fx001"
        ).parse({"104": 1, "101": True}, None)
        self.assertIsNone(invalid.observation.running)
        self.assertIsNone(invalid.observation.voltage_v)

    def test_usb_malformed_header_tail_and_missing_field_rejected(self):
        reader = BW600CandidateReader(CandidateTransport.USB, "synthetic:fx001")
        frame = usb_live()
        for bad in (
            frame[:-1], frame + b"\x00",
            b"\x00" + frame[1:],
            frame[:2] + b"\x02" + frame[3:],
            frame[:-2] + b"\x00\x00",
        ):
            with self.subTest(frame=bad[:7]), self.assertRaises(ValueError):
                reader.parse(bad, usb_settings())
        self.assertIsNone(reader.parse(usb_live(), None).settings)

    def test_missing_external_physical_witness_always_fails_to_qualify(self):
        p = program()
        c = BW600CandidateReader(
            CandidateTransport.USB, "synthetic:fx001"
        ).parse(usb_live(), usb_settings())
        self.assertIsNone(admit_discharge_sample(
            c, None, p, previous_witness=None))
        for key in _EXTERNAL_REQUIRED:
            with self.subTest(key=key):
                self.assertIsNone(admit_discharge_sample(
                    c, witness(**{key: False}), p,
                    previous_witness=None))
                self.assertIsNone(admit_discharge_sample(
                    c, witness(**{key: None}), p,
                    previous_witness=None))

    def test_explicit_external_physical_witness_allows_only_software_bridge(self):
        p = program()
        for transport, live, settings in (
            (CandidateTransport.USB, usb_live(), usb_settings()),
            (CandidateTransport.WIFI, wifi_live(), wifi_settings()),
        ):
            with self.subTest(transport=transport):
                reader = BW600CandidateReader(transport, "synthetic:fx001")
                candidate = reader.parse(live, settings)
                first = witness(time_s=0.)
                second = witness(time_s=10., seq=1)
                s0 = admit_discharge_sample(
                    candidate, first, p, previous_witness=None)
                s1 = admit_discharge_sample(
                    candidate, second, p, previous_witness=first)
                self.assertIsNotNone(s0)
                self.assertIsNotNone(s1)
                attempt = DischargeAttempt("synthetic:case", p, 0.)
                t0 = observe_discharge(attempt, s0)
                t1 = observe_discharge(t0.attempt, s1)
                self.assertIs(t1.decision.reason, Reason.CONTINUE)
                self.assertAlmostEqual(t1.attempt.observed_ah, 3 * 10 / 3600)
                self.assertFalse(t1.metadata()["off_proven"])
                self.assertFalse(t1.metadata()["actuator_authority"])
                self.assertIs(finalize_observed_discharge(
                    t1, independent_physical_load_off=True,
                    total_exposure_until_physical_off_bounded=True,
                    full_protocol_coverage_verified=True), Result.PENDING)

    def test_replay_and_reconnect_invalidates_any_prior_conversion(self):
        p = program()
        candidate = BW600CandidateReader(
            CandidateTransport.USB, "synthetic:fx001"
        ).parse(usb_live(), usb_settings())
        first = witness(time_s=0., seq=8)
        for attempt in (
            replace(first, sequence=8, monotonic_s=10, actual_adc_conversion_reference="adc:later"),
            replace(first, sequence=9, monotonic_s=10),
            replace(first, sequence=9, monotonic_s=10, epoch="fx:epoch2"),
            replace(first, sequence=9, monotonic_s=0),
            replace(first, sequence=9, monotonic_s=10, verified_device_reference="other"),
        ):
            with self.subTest(attempt=attempt):
                self.assertIsNone(admit_discharge_sample(
                    candidate, attempt, p, previous_witness=first))
        # Stop is fail-closed if conversion admission fails.
        tick0 = observe_discharge(
            DischargeAttempt("synthetic:case", p, 0.),
            admit_discharge_sample(candidate, witness(), p, previous_witness=None))
        tick1 = observe_discharge(tick0.attempt, None)
        self.assertEqual(tick1.decision.reason, Reason.DATA)
        self.assertTrue(tick1.decision.request_off)

    def test_forged_raw_and_settings_or_missing_current_never_qualify(self):
        p = program()
        reader = BW600CandidateReader(
            CandidateTransport.WIFI, "synthetic:fx001")
        for live, setting in (
            ({"101":1260,"104":True},wifi_settings()),
            ({**wifi_live(), "102":4000},wifi_settings()),
            (wifi_live(), {**wifi_settings(),"109":500}),
            (wifi_live(), {**wifi_settings(),"112":1050}),
            ({**wifi_live(), "104":False},wifi_settings()),
            (wifi_live(), {"108":"CV","109":300,"112":1080}),
        ):
            with self.subTest(live=live,setting=setting):
                self.assertIsNone(admit_discharge_sample(
                    reader.parse(live,setting),witness(),p,
                    previous_witness=None))

    def test_invalid_transport_and_device_identity(self):
        with self.assertRaises(ValueError):
            BW600CandidateReader("WIFI","fake")
        with self.assertRaises(ValueError):
            BW600CandidateReader(CandidateTransport.WIFI,"")
        with self.assertRaises(ValueError):
            BW600CandidateReader(CandidateTransport.WIFI,"x").parse(b"USB")


class CDCInterlockProofTests(unittest.TestCase):
    def test_qualified_path_requires_fresh_epoch_revision_and_physical_proof(self):
        observed = PathEvidence(
            ChargePath.OPEN, 1, 7, True, True,
            reference="isolated:nonconduction:fixture",
        )
        self.assertEqual(
            applicable_path(observed, epoch=1, revision=7),
            (ChargePath.OPEN, True, False),
        )
        for e, r in ((1,8),(2,7),(0,7)):
            self.assertEqual(
                applicable_path(observed,epoch=e,revision=r),
                (ChargePath.UNKNOWN,False,False),
            )
        self.assertEqual(
            applicable_path(replace(observed,physically_qualified=False),
                            epoch=1,revision=7),
            (ChargePath.UNKNOWN,False,False),
        )
        self.assertEqual(
            applicable_path(replace(observed,independent_nonconduction_proven=False),
                            epoch=1,revision=7),
            (ChargePath.UNKNOWN,False,False),
        )
        self.assertEqual(
            applicable_path(replace(observed,reference=""),
                            epoch=1,revision=7),
            (ChargePath.UNKNOWN,False,False),
        )
        # A closed path needs separate electrical proof; a controller flag
        # or command ACK cannot set independently_charge_ready.
        self.assertEqual(
            applicable_path(replace(
                observed,path=ChargePath.CLOSED,
                independent_nonconduction_proven=False,
                independently_charge_ready=False),
                epoch=1,revision=7),
            (ChargePath.UNKNOWN,False,False),
        )

    def test_no_gpio_switch_capability_remains_hold_and_no_automatic_on(self):
        for goal in ("CHARGE","DISCHARGE","REST"):
            f=InterlockFacts(
                rd=OutputState.OFF,bw=OutputState.OFF,
                path=ChargePath.UNKNOWN,fresh=True,safety_ok=True,
                admitted=True,independent_switch_control=None)
            self.assertIs(propose_next(goal,f),Request.HOLD)

    def test_known_safe_off_and_path_proven_required_for_on(self):
        f=InterlockFacts(
            rd=OutputState.OFF,bw=OutputState.OFF,
            path=ChargePath.OPEN,fresh=True,safety_ok=True,
            admitted=True,independent_switch_control=True,
            nonconducting=True)
        self.assertIs(propose_next("DISCHARGE",f),Request.BW_ON)
        self.assertIs(propose_next("CHARGE",f),Request.CLOSE_PATH)
        closed=replace(f,path=ChargePath.CLOSED,
                       nonconducting=False,charge_path_ready=True)
        self.assertIs(propose_next("CHARGE",closed),Request.RD_ON)
        self.assertIs(propose_next("DISCHARGE",closed),Request.OPEN_PATH)
        self.assertIs(propose_next("REST",f),Request.WAIT)

    def test_stop_priority_and_exhaustive_6912_cross_product(self):
        found=set()
        count=0
        for rd,bw,path,fresh,control,safe,admitted,noncond,ready,goal in product(
            OutputState,OutputState,ChargePath,
            *((False,True),)*6,
            ("CHARGE","DISCHARGE","REST","STOP"),
        ):
            facts=InterlockFacts(rd,bw,path,fresh,control,safe,
                                admitted,noncond,ready)
            req=propose_next(goal,facts)
            found.add(req); count+=1
            if req in (Request.RD_ON,Request.BW_ON):
                self.assertIs(rd,OutputState.OFF)
                self.assertIs(bw,OutputState.OFF)
                self.assertTrue(fresh and safe and admitted)
                if req is Request.RD_ON:
                    self.assertEqual(goal,"CHARGE")
                    self.assertIs(path,ChargePath.CLOSED)
                    self.assertTrue(ready)
                else:
                    self.assertEqual(goal,"DISCHARGE")
                    self.assertIs(path,ChargePath.OPEN)
                    self.assertTrue(noncond)
            if req in (Request.OPEN_PATH,Request.CLOSE_PATH):
                self.assertIs(rd,OutputState.OFF)
                self.assertIs(bw,OutputState.OFF)
                self.assertTrue(control)
            if not fresh or not safe:
                self.assertIs(req,Request.STOP_ALL)
            if goal=="STOP":
                self.assertNotIn(req,(
                    Request.RD_ON,Request.BW_ON,Request.CLOSE_PATH))
        self.assertEqual(count,6912)
        self.assertEqual(found,set(Request))

    def test_independent_matched_voltage_loss_does_not_assign_charger_voltage(self):
        loss=qualified_terminal_path_loss(
            14.7,14.2,5.,independent_simultaneous_evidence=True,
            uncertainty_v=.02,uncertainty_i=.05)
        self.assertAlmostEqual(loss[0],.5)
        self.assertAlmostEqual(loss[1],2.5)
        self.assertLess(loss[2][0],2.5)
        self.assertGreater(loss[2][1],2.5)
        self.assertIsNone(qualified_terminal_path_loss(
            14.7,14.2,5.,independent_simultaneous_evidence=False,
            uncertainty_v=.02,uncertainty_i=.05))
        self.assertIsNone(qualified_terminal_path_loss(
            14,14.5,5.,independent_simultaneous_evidence=True,
            uncertainty_v=.02,uncertainty_i=.05))


class BW600ReadOnlyModuleTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_module_manager_explicit_installer_and_shutdown_no_io(self):
        from runtime.optional_modules import ModuleManager, ModuleSpec
        spec=ModuleSpec("bw600","integrations.bw600",
                        "integrations.bw600.module")
        env={"RD6018_MODULE_BW600":"0"}
        app=SimpleNamespace(
            bw600_candidate_transport=CandidateTransport.USB,
            bw600_candidate_device_reference="synthetic:fx001")
        with patch.dict("os.environ",env):
            manager=ModuleManager((spec,))
            self.assertFalse(manager.install("bw600",app))
            self.assertFalse(hasattr(app,"bw600_candidate_reader"))
        with patch.dict("os.environ",{"RD6018_MODULE_BW600":"1"}):
            manager=ModuleManager((spec,))
            self.assertTrue(manager.install("bw600",app))
            self.assertTrue(hasattr(app,"bw600_candidate_reader"))
            self.assertTrue(manager.install("bw600",app))
            await manager.shutdown(app)
            self.assertFalse(hasattr(app,"bw600_candidate_reader"))

    async def test_virtual_rd_existing_owner_unchanged_by_bw_observation(self):
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        port=build_port(esp,quarantine=False)
        reg_before=list(esp.rd.writes)
        commands_before=list(esp.commands)
        rd_live=await port.read_live()
        self.assertEqual(rd_live["output_state_code_v2"],0)
        candidate=BW600CandidateReader(
            CandidateTransport.USB,"synthetic:fx001"
        ).parse(usb_live(),usb_settings())
        self.assertFalse(candidate.describe()["physical_load_on_proven"])
        self.assertIs(propose_next("DISCHARGE",InterlockFacts(
            rd=OutputState.OFF,bw=OutputState.UNKNOWN,
            path=ChargePath.UNKNOWN,fresh=False,safety_ok=False)),Request.STOP_ALL)
        self.assertEqual(esp.rd.writes,reg_before)
        self.assertEqual(esp.commands,commands_before)
        self.assertEqual(esp.rd.fc03(18)[0],0)


class CandidateBoundaryHardeningTests(unittest.TestCase):
    def test_changing_usb_to_wifi_in_one_d18_session_invalidates_coverage(self):
        p=program()
        c0=BW600CandidateReader(
            CandidateTransport.USB,"synthetic:fx001").parse(
                usb_live(),usb_settings())
        c1=BW600CandidateReader(
            CandidateTransport.WIFI,"synthetic:fx001").parse(
                wifi_live(),wifi_settings())
        w0=witness(time_s=0.,seq=1)
        w1=witness(time_s=10.,seq=2)
        first=admit_discharge_sample(c0,w0,p,previous_witness=None)
        second=admit_discharge_sample(c1,w1,p,previous_witness=w0)
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertNotEqual(first.source_reference,second.source_reference)
        tick=observe_discharge(
            DischargeAttempt("synthetic:one_load_session",p,0.),first)
        t2=observe_discharge(tick.attempt,second)
        self.assertIs(t2.decision.reason,Reason.DATA)
        self.assertFalse(t2.attempt.qualified_coverage)
        self.assertEqual(t2.observed_delta_ah,0.)

    def test_tolerance_cannot_weaken_cutoff_or_raise_load_setting(self):
        p=program()
        reader=BW600CandidateReader(CandidateTransport.WIFI,"synthetic:fx001")
        weak_cutoff=reader.parse(
            wifi_live(),{**wifi_settings(),"112":1079})
        self.assertIsNone(admit_discharge_sample(
            weak_cutoff,replace(witness(),cutoff_agreement_limit_v=5.),
            p,previous_witness=None))
        high_current_setting=reader.parse(
            wifi_live(),{**wifi_settings(),"109":301})
        self.assertIsNone(admit_discharge_sample(
            high_current_setting,replace(witness(),
                                         setpoint_agreement_limit=100.),
            p,previous_witness=None))
        low_current_setting=reader.parse(
            wifi_live(),{**wifi_settings(),"109":299})
        self.assertIsNone(admit_discharge_sample(
            low_current_setting,replace(witness(),
                                        setpoint_agreement_limit=100.),
            p,previous_witness=None))

    def test_cdc_bad_reference_type_is_refused_not_used_as_physical_proof(self):
        with self.assertRaises(ValueError):
            PathEvidence(ChargePath.OPEN,1,1,True,True,reference=1)

    def test_candidate_modules_are_inert_no_network_no_io_no_timers(self):
        import inspect
        from runtime.discharge import (
            bw600_candidate_codec,bw600_candidate_reader,cdc_interlock,
        )
        from integrations.bw600 import module
        for item in (
            bw600_candidate_codec,bw600_candidate_reader,
            cdc_interlock,module,
        ):
            text=inspect.getsource(item)
            for forbidden in (
                "import tinytuya","import serial","import requests",
                "import socket","import aiohttp","async def",
                "time.sleep(","open_connection(",
                "asyncio.create_task(",
            ):
                self.assertNotIn(forbidden,text)
