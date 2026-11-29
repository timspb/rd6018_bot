"""Shared numerical evidence; distinct established caller policies."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from runtime.charge.evidence.reversal import (
    Confirmation, advance_confirmation, extreme_updated, reversal_reached,
)
from runtime.charge.evidence.manual_delta import (
    ManualDeltaEvidencePolicy, ManualDeltaEvidenceState, ManualDeltaSample,
    evaluate_manual_delta_evidence,
)
from application.analytical_observation import attach_manual_delta_result
from runtime.charge.evidence.analytical_conclusion import project_observation, conclusion_metadata
from recovery_session import RecoveryTracePoint


class SharedReversalTests(unittest.TestCase):
    def test_numeric_conventions_preserve_exact_boundary_and_hysteresis(self):
        self.assertTrue(reversal_reached(1.,1.05,.05,minimum=True,absolute_boundary=True))
        self.assertTrue(reversal_reached(15.,14.95,.05,minimum=False,absolute_boundary=True))
        self.assertFalse(extreme_updated(1.,.997,minimum=True,hysteresis=.005))
        self.assertTrue(extreme_updated(1.,.997,minimum=True))
        self.assertTrue(extreme_updated(None,15.,minimum=False))
    def test_confirmation_reset_semantics_are_explicit(self):
        state=Confirmation(2,100.)
        manual=advance_confirmation(state,now=110.,spacing=60.,candidate=False,
                                    reset=True,clear_clock_on_reset=False)
        auto=advance_confirmation(state,now=110.,spacing=50.,candidate=False,
                                  reset=True,clear_clock_on_reset=True)
        self.assertEqual(manual,Confirmation(0,100.))
        self.assertEqual(auto,Confirmation(0,None))
        self.assertEqual(advance_confirmation(manual,now=159.,spacing=60.,candidate=True,
                         reset=False,clear_clock_on_reset=False),manual)
        self.assertEqual(advance_confirmation(manual,now=160.,spacing=60.,candidate=True,
                         reset=False,clear_clock_on_reset=False),Confirmation(1,160.))
    def test_manual_result_projected_without_second_evaluation(self):
        state=ManualDeltaEvidenceState(imin=1.)
        result=evaluate_manual_delta_evidence(state,ManualDeltaEvidencePolicy(.05,.05),
              ManualDeltaSample("cv",15.,1.05),started_at=0.,now=180.)
        conclusion=project_observation(RecoveryTracePoint(180.,"manual:mix",15.,1.05,25.),
                      session_id="manual",output_on=True,source="manual",native_fresh=True)
        host=SimpleNamespace(_analytical_conclusion=conclusion)
        with patch("runtime.charge.evidence.manual_delta.evaluate_manual_delta_evidence",
                   side_effect=AssertionError("duplicate analysis")):
            attach_manual_delta_result(host,result)
        c=host._analytical_conclusion
        self.assertIs(c.operator_delta,result)
        self.assertIsNone(c.signals)
        self.assertIsNone(c.comparable_window)
        self.assertEqual(c.functional.effect.value,"UNKNOWN")
        self.assertEqual(conclusion_metadata(c)["operator_delta"]["state"]["confirmations"],1)
