import unittest
from tools.replay_recovery_trace_json import replay_trace


class RecoveryTraceReplayTests(unittest.TestCase):
    def test_explicit_cv_flags_replayed_without_actuation(self):
        rows=[[float(t),"Main Charge",0,1,14.7,1+0.7*t/2700,26.0,1]
              for t in range(0,2701,30)]
        result=replay_trace({"session_id":"test-cv","rows":rows})
        self.assertEqual(result["valid_samples"],91)
        self.assertEqual(result["ambiguous_mode_rows"],0)
        self.assertIsNotNone(result["first_d175_candidate_at_s"])
        self.assertFalse(result["physical_actuation"])

    def test_ambiguous_mode_breaks_history(self):
        rows=[[float(t),"Main Charge",0,1,14.7,1.,26.,1] for t in range(0,601,30)]
        rows.append([630.,"Main Charge",0,0,14.7,1.,26.,1])
        rows.extend([float(t),"Main Charge",0,1,14.7,1.,26.,1]
                    for t in range(660,1201,30))
        result=replay_trace({"session_id":"ambiguous","rows":rows})
        self.assertEqual(result["ambiguous_mode_rows"],1)
        self.assertEqual(result["invalid_samples"],1)
        self.assertIsNone(result["first_d175_candidate_at_s"])

    def test_malformed_record_rejected(self):
        with self.assertRaises(ValueError):
            replay_trace({"rows":[[1,2,3]]})
