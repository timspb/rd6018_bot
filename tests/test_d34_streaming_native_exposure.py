"""D34.10b original D08 Native interval credit over a realistic long stage."""
from __future__ import annotations

import unittest
from runtime.telemetry.recovery_exposure_stream import RecoveryExposureStream
from runtime.telemetry.accumulator import summarize_recovery_exposure
from tests.test_d08_exposure_trace import sample


class StreamingExposure(unittest.TestCase):
    def test_long_charge_does_not_hit_arbitrary_2400_callback_limit(self):
        stream=RecoveryExposureStream(max_gap_s=10.)
        for t in range(100,6101):
            stream.observe(sample(t,i=2.,p=28.))
        observed=stream.summary()
        self.assertEqual(observed["accepted_intervals"],6000)
        self.assertEqual(observed["consumed_cadence"]["count"],6000)
        self.assertAlmostEqual(observed["observed_on_interval_s"],6000.)
        self.assertAlmostEqual(observed["estimated_ah"],2.*6000/3600)
        self.assertAlmostEqual(observed["estimated_wh"],28.*6000/3600)
        self.assertEqual(len(stream._high_water),1)
        self.assertFalse(hasattr(stream,"samples"))
        self.assertFalse(observed["budget_eligible"])

    def test_stream_and_original_batch_are_identical_across_replay_and_gap(self):
        cohort=[sample(100),sample(130),sample(100),sample(160),
                None,sample(200),sample(210),sample(235)]
        stream=RecoveryExposureStream(max_gap_s=30.)
        for item in cohort:
            stream.observe(item)
        self.assertEqual(stream.summary(),
                         summarize_recovery_exposure(cohort,max_gap_s=30.))

    def test_early_broken_interval_cannot_bridge_into_later_tick(self):
        stream=RecoveryExposureStream(max_gap_s=10.)
        for t in (100,105,107,117,129,130):
            stream.observe(sample(t))
        observed=stream.summary()
        self.assertEqual(observed["accepted_intervals"],4)
        self.assertAlmostEqual(observed["observed_on_interval_s"],18.)
        self.assertEqual(observed["rejected_intervals"],1)
