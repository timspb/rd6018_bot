"""Native frame boundary tests, using actual FX captures and synthetic corruptions."""
from __future__ import annotations
from dataclasses import replace
import json
from pathlib import Path
import unittest

from runtime.discharge.bw600_native_frames import (
    LIVE_ENTITY, SETTINGS_ENTITY, NativeFrameStream, NativeReportPair, decode_native_frame,
)
from runtime.discharge.bw600_candidate_reader import BW600CandidateReader, CandidateTransport
from runtime.discharge.bw600_candidate_codec import magnitude_from_wifi
from application.bw600_existing_discharge_tick import advance_existing_bw600_discharge
from runtime.discharge.offline_monitor import DischargeAttempt
from runtime.discharge.stop_policy import Reason
from tests.test_d18_discharge_offline import program

FIXTURE = Path(__file__).parent / "fixtures" / "bw600_fx_native_off_frames.json"

def events():
    return json.loads(FIXTURE.read_text())

def pair_from_capture():
    stream=NativeFrameStream()
    for item in events():
        stream.ingest(item["entity"],item["raw"],item["received_s"])
        pair=stream.take(item["received_s"])
        if pair is not None:
            return pair
    raise AssertionError("no complete fresh pair")

class NativeFrames(unittest.TestCase):
    def test_real_capture(self):
        rows=events()
        stream=NativeFrameStream()
        pairs=[]
        for item in rows:
            stream.ingest(item["entity"],item["raw"],item["received_s"])
            pair=stream.take(item["received_s"])
            if pair is not None:
                pairs.append(pair)
                self.assertIsNone(stream.take(item["received_s"]))
        self.assertGreaterEqual(len(pairs),6)
        reader=BW600CandidateReader(CandidateTransport.WIFI,"test:fx")
        for pair in pairs:
            c=reader.parse(pair)
            self.assertEqual(c.observation.voltage_v,12.91)
            self.assertEqual(magnitude_from_wifi(c.observation),0)
            self.assertFalse(c.observation.running)
            self.assertFalse(c.observation.direction_known)
            self.assertEqual(c.settings.target,1.)
            self.assertEqual(c.settings.cutoff_v,12.)
            self.assertEqual(c.settings.time_s,36.)
            self.assertIsNone(c.settings.ocp_a)
            self.assertIsNone(c.settings.opp_w)
            self.assertEqual(len(c.native_frame_references),2)
            self.assertFalse(c.describe()["physical_load_off_proven"])
            self.assertNotIn("112",dict(c.observation.raw))
    def test_cached_callbacks_and_replayed_reports(self):
        s=NativeFrameStream()
        rows=events()
        for row in rows[:2]:
            s.ingest(row["entity"],row["raw"],0.)
        self.assertIsNone(s.take(0.))
        for row in rows[:2]:
            s.ingest(row["entity"],row["raw"],1.)
        self.assertIsNone(s.take(1.))
    def test_checksum_length_and_epoch(self):
        row=events()[0]
        v=row["raw"]
        with self.assertRaises(ValueError):
            decode_native_frame(v[:-2]+("00" if v[-2:]!="00" else "ff"))
        with self.assertRaises(ValueError):
            decode_native_frame(v[:-2])
        s=NativeFrameStream()
        s.ingest(row["entity"],v,0.)
        with self.assertRaises(ValueError):
            s.ingest(row["entity"],("deadbeef" if v[:8]!="deadbeef" else "cafebabe")+v[8:],1.)
        self.assertTrue(s.invalid)
        self.assertIsNone(s.take(1.))
    def test_unrelated_settings_and_forged_decoded_mapping(self):
        pair=pair_from_capture()
        with self.assertRaises(ValueError):
            NativeReportPair(pair.live,replace(pair.settings,tick_ms=pair.live.tick_ms+2501))
        with self.assertRaises(ValueError):
            NativeReportPair(replace(pair.live,dps={**pair.live.dps,104:True}),pair.settings)
    def test_stale_pair(self):
        s=NativeFrameStream()
        for row in events()[:6]:
            s.ingest(row["entity"],row["raw"],0.)
        self.assertIsNone(s.take(3.))
    def test_real_frame_is_not_external_witness(self):
        pair=pair_from_capture()
        reader=BW600CandidateReader(CandidateTransport.WIFI,"test:fx")
        attempt=DischargeAttempt("test:cc",program(),0.)
        result=advance_existing_bw600_discharge(attempt,reader=reader,wire_live=pair,
            wire_settings=None,physical=None,previous_physical=None)
        self.assertIs(result.decision.reason,Reason.DATA)
        self.assertTrue(result.decision.request_off)
        self.assertEqual(result.attempt.observed_ah,0.)
        with self.assertRaises(ValueError):
            BW600CandidateReader(CandidateTransport.USB,"test:fx").parse(pair)
