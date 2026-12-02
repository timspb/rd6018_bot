import struct
import unittest
from bw600_observation import project_candidate
from runtime.discharge.bw600_candidate_reader import BW600CandidateReader,CandidateTransport

class BWProjection(unittest.TestCase):
    def test_wifi_single_frame_no_inferred_sign(self):
        reader=BW600CandidateReader(CandidateTransport.WIFI,"fixture")
        candidate=reader.parse({"101":1260,"102":1234,"104":True,"118":260})
        got=project_candidate(candidate,received_at_s=100,epoch="e",sequence=1)
        self.assertAlmostEqual(got["raw_voltage_v"],12.6)
        self.assertAlmostEqual(got["raw_current_magnitude_a"],1.234)
        self.assertEqual(got["raw_probe_c"],26)
        self.assertTrue(got["raw_software_run"])
        self.assertIsNone(got["raw_signed_current_a"])
        self.assertIsNone(got["battery_signed_current_a"])
        self.assertIsNone(got["physical_load_state"])
        self.assertIsNone(got["sample_at_s"])
        later=project_candidate(reader.parse({"104":False}),received_at_s=101,epoch="e",sequence=2)
        self.assertIsNone(later["raw_voltage_v"])
        self.assertIsNone(later["raw_current_magnitude_a"])
        self.assertFalse(later["raw_software_run"])
        self.assertIsNone(later["physical_load_state"])
    def test_usb_sign_is_raw_only(self):
        frame=bytearray(64)
        frame[:4]=bytes((0xaa,5,1,5));frame[-2:]=bytes((0xee,0xff))
        struct.pack_into("<I",frame,8,12600)
        struct.pack_into("<I",frame,12,1000)
        frame[52]=1;frame[60]=128
        c=BW600CandidateReader(CandidateTransport.USB,"fixture").parse(bytes(frame))
        got=project_candidate(c,received_at_s=100,epoch="e",sequence=1)
        self.assertEqual(got["raw_signed_current_a"],-1)
        self.assertTrue(got["raw_direction_known_by_wire"])
        self.assertFalse(got["direction_qualified"])
        self.assertIsNone(got["battery_voltage_v"])
    def test_invalid_identity(self):
        c=BW600CandidateReader(CandidateTransport.WIFI,"fixture").parse({})
        with self.assertRaises(ValueError):
            project_candidate(c,received_at_s=100,epoch="",sequence=1)

if __name__=="__main__":unittest.main()
