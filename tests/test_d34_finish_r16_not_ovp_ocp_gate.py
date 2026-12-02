"""D34/D08 model FINISH follows current R16 safety canon.

OVP/OCP thresholds remain readable/controllable but cannot substitute for
actual measured V/I/T, hardware protection R16, or verified edge OFF.
"""
from __future__ import annotations

import unittest

from application.finish_native_evidence import qualify_native_finish_protections
from tests import test_d08_finish_existing_stage_execution as previous_owner
from tests.test_d08_manufacturer_finish_program import program


class FinishProtectionSourceTests(unittest.TestCase):
    def test_native_r16_opp_trips_but_ovp_ocp_thresholds_do_not(self):
        for r16,allowed in ((0,True),(1,True),(2,True),
                            (3,False),(99,False)):
            with self.subTest(r16=r16):
                report=previous_owner.ActualFinishOwnerTests.on_native(
                    .2,stamp=220.,generation=5)
                report["protection_code"]=r16
                # Artificially incompatible OVP/OCP setpoint values MUST
                # not create a new bot software protection policy.
                report["ovp"]=30.
                report["ocp"]=12.
                self.assertIs(
                    qualify_native_finish_protections(
                        report,program=program(),now_monotonic=220.,
                        expected_generation=5,expected_stamp=220.),
                    allowed)

    def test_stale_or_other_native_epoch_does_not_authorize_finish(self):
        report=previous_owner.ActualFinishOwnerTests.on_native(
            .2,stamp=220.,generation=5)
        for kwargs in (
            {"now_monotonic":300.,
             "expected_generation":5,"expected_stamp":220.},
            {"now_monotonic":220.,
             "expected_generation":4,"expected_stamp":220.},
            {"now_monotonic":220.,
             "expected_generation":5,"expected_stamp":100.},
        ):
            with self.subTest(kwargs=kwargs):
                self.assertFalse(qualify_native_finish_protections(
                    report,program=program(),**kwargs))


if __name__=="__main__":
    unittest.main()
