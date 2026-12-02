"""Existing RD recovery integrator and D18 reducer across stage visits."""
from __future__ import annotations

import unittest

from runtime.charge.analytics.research_exposure_summary import (
    summarize_program_observed_exposure,
)
from tests.test_d08_exposure_trace import sample
from tests.test_d18_discharge_offline import begin, program, sample as load_sample
from runtime.discharge.offline_monitor import observe_discharge
from runtime.discharge.program import DischargeProgram


class D34ObservedDoseTests(unittest.TestCase):
    def test_existing_rd_and_bw_integrals_keep_per_visit_and_whole_program(self):
        session="original:research:17"
        a=(session,"charge",1)
        b=(session,"charge",2)
        rd=[
            sample(100,i=1,p=14,segment=a),
            sample(130,i=2,p=28,segment=a),
            sample(140,i=1,p=14,segment=b),
            sample(170,i=1,p=14,segment=b),
        ]
        load=begin(program(DischargeProgram.PARTIAL))
        tick=None
        for t,voltage in ((0,12.6),(10,12.),(20,11.8)):
            tick=observe_discharge(load,load_sample(t,voltage,3.))
            load=tick.attempt
        result=summarize_program_observed_exposure(
            rd_exposure_samples=rd,
            discharge_ticks={("load",1):tick},session_id=session,
            max_gap_s=60)
        by_visit={(s["stage"],s["visit"]):s for s in result["stages"]}
        self.assertAlmostEqual(by_visit["charge",1]["observed_charge_ah"],45/3600)
        self.assertAlmostEqual(by_visit["charge",2]["observed_charge_ah"],30/3600)
        self.assertAlmostEqual(result["program_observed_charge_ah"],75/3600)
        self.assertAlmostEqual(result["program_observed_charge_wh"],(630+420)/3600)
        self.assertAlmostEqual(result["program_observed_discharge_ah"],
                               tick.attempt.observed_ah)
        self.assertEqual(len(result["stages"]),3)
        self.assertTrue(result["observed_intervals_only"])
        self.assertFalse(result["complete_exposure_coverage_proven"])
        self.assertFalse(result["electrical_dose_limit_proven"])

    def test_gap_reconnect_duplicate_d18_does_not_create_charge_or_capacity(self):
        session="original:research:17"
        rd=[sample(100,segment=(session,"charge",1)),
            sample(130,segment=(session,"charge",2)),
            sample(160,segment=(session,"charge",1),generation=6)]
        result=summarize_program_observed_exposure(
            rd_exposure_samples=rd,discharge_ticks={},
            session_id=session,max_gap_s=45)
        self.assertEqual(result["program_observed_charge_ah"],0)
        self.assertEqual(result["program_observed_charge_wh"],0)
        self.assertFalse(result["capacity_from_unknown_soc"])


if __name__=="__main__":
    unittest.main()
