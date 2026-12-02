"""Native-based FINISH policy: positive, interrupted and protective paths.

Tests use synthetic model bounds solely as a virtual battery. No physical
RD6018 connection, new timer, additional polling process or battery settings.
"""
from __future__ import annotations

import unittest

from application.finish_native_evidence import NativeFinishWindow
from runtime.charge.strategy.manufacturer_finish_program import (
    FinishDisposition, decide_finish,
)
from tests.test_d08_manufacturer_finish_program import program


class NativeFinishWindowTests(unittest.TestCase):
    def setUp(self):
        self.model=program()
        self.window=NativeFinishWindow()

    def observed(self, now, current=.2, *, cv=True, temp=25.,
                 off_upper=15., guarded=True, voltage=14.):
        return self.window.observe(
            program=self.model, step_entered_s=100., energization_lower_bound_s=95., now_s=float(now),
            voltage_v=float(voltage),current_a=float(current),
            temp_c=float(temp),native_cv=cv,
            through_off_upper_s=off_upper,
            physical_guard_proven=guarded,
            native_protections_qualified=True,
        )

    def test_contiguous_native_cv_end_condition_becomes_true_without_manual_ack(self):
        for timestamp in (110,170,230,290,350,400):
            obs=self.observed(timestamp)
            self.assertIs(decide_finish(self.model,obs).disposition,
                          FinishDisposition.OBSERVE)
        final=self.observed(410)
        self.assertEqual(final.reviewed_endpoint_hold_s,300.)
        decision=decide_finish(self.model,final)
        self.assertIs(decision.disposition,FinishDisposition.REQUEST_OFF_ENDPOINT)
        self.assertTrue(decision.request_off)
        self.assertFalse(decision.can_claim_completed)
        self.assertFalse(decision.may_actuate)

    def test_cv_flag_without_current_taper_is_not_endpoint(self):
        self.observed(110,.3)
        self.observed(170,.3)
        self.observed(230,.3)
        last=self.observed(410,.3)
        self.assertEqual(last.reviewed_endpoint_hold_s,0.)
        self.assertIs(decide_finish(self.model,last).disposition,
                      FinishDisposition.OBSERVE)

    def test_current_tail_in_actual_cc_is_not_cv_endpoint(self):
        for timestamp in (110,170,230,290,350,410):
            last=self.observed(timestamp,cv=False)
        self.assertEqual(last.reviewed_endpoint_hold_s,0.)
        self.assertFalse(last.free_cv_qualified)
        self.assertIs(decide_finish(self.model,last).disposition,
                      FinishDisposition.OBSERVE)

    def test_missing_native_intervals_and_regulator_changes_reset_tail_clock(self):
        for timestamp in (110,170,230):
            self.observed(timestamp)
        gap=self.observed(350)
        self.assertEqual(gap.reviewed_endpoint_hold_s,0.)
        self.assertEqual(self.observed(400).reviewed_endpoint_hold_s,50.)
        changed=self.observed(450,cv=False)
        self.assertEqual(changed.reviewed_endpoint_hold_s,0.)
        self.assertEqual(self.observed(500).reviewed_endpoint_hold_s,0.)

    def test_no_physical_stop_upper_never_establishes_positive_finish(self):
        for now in (110,170,230,290,350,410):
            obs=self.observed(now,off_upper=None,guarded=False)
        self.assertEqual(obs.reviewed_endpoint_hold_s,300.)
        self.assertIs(decide_finish(self.model,obs).disposition,
                      FinishDisposition.REQUEST_OFF_DATA)

    def test_temperature_and_wall_clock_cumulative_limits_outrank_tail(self):
        for t in (110,170,230,290,350):
            self.observed(t)
        self.assertIs(decide_finish(
            self.model,self.observed(410,temp=35.)).disposition,
            FinishDisposition.REQUEST_OFF_SAFETY)
        late=NativeFinishWindow()
        observation=late.observe(
            program=self.model,step_entered_s=100.,energization_lower_bound_s=95.,now_s=3550.,
            voltage_v=14.,current_a=.2,temp_c=25.,native_cv=True,
            through_off_upper_s=100.,physical_guard_proven=True,
            native_protections_qualified=True)
        self.assertIs(decide_finish(self.model,observation).disposition,
                      FinishDisposition.REQUEST_OFF_LIMIT)

    def test_replayed_timestamp_does_not_accumulate_hold(self):
        self.observed(110)
        with self.assertRaisesRegex(ValueError,"replayed"):
            self.observed(110)
        self.assertEqual(self.observed(170).reviewed_endpoint_hold_s,60.)


if __name__ == "__main__":
    unittest.main()
