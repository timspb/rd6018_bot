"""One existing observation -> shared typed conclusion; no new analyzer."""
import unittest
from unittest.mock import patch
from recovery_shadow import ShadowRecoveryRuntime
from recovery_session import RecoveryTracePoint
from battery_fault_engine import BatteryFaultContext, assess_battery_fault
from runtime.charge.evidence.analytical_conclusion import project_analytical_conclusion, conclusion_metadata
from runtime.charge.evidence.service_assessment import FunctionalResult, FunctionalAssessment, UsefulEffect


class ConclusionTests(unittest.TestCase):
    def test_projection_uses_existing_record_not_second_analysis(self):
        r=ShadowRecoveryRuntime(battery_id="test",started_at=1.)
        record=r.observe(RecoveryTracePoint(30.,"Main Charge",14.7,.2,25.,True,14.7))
        with patch.object(r.tracker._analyzer,"observe",side_effect=AssertionError("double analysis")):
            c=project_analytical_conclusion(record,session_id="test:1",battery_id="test",
                 output_on=True,history=r.tracker.evidence,native_fresh=True)
        self.assertIs(c.signals,record.analysis)
        self.assertIs(c.observation,record.point)
        self.assertIs(c.history,r.tracker.evidence)
        self.assertEqual(c.functional,FunctionalResult())
        self.assertIsNone(c.comparable_window)
        self.assertEqual(conclusion_metadata(c)["useful_effect"],"UNKNOWN")

    def test_neutral_off_invalid_sample_not_valid_evidence(self):
        r=ShadowRecoveryRuntime(battery_id="test",started_at=1.)
        record=r.observe(RecoveryTracePoint(30.,"Main Charge",float("nan"),0.,25.),output_is_on=False)
        c=project_analytical_conclusion(record,output_on=False,native_fresh=True,comparable_window=True)
        self.assertFalse(c.sample_valid)
        self.assertIsNone(c.comparable_window)

    def test_independent_function_and_effect_and_diagnostic_veto_distinct(self):
        r=ShadowRecoveryRuntime(battery_id="test",started_at=1.)
        record=r.observe(RecoveryTracePoint(30.,"Main Charge",14.7,.2,25.,True,14.7))
        report=assess_battery_fault(BatteryFaultContext(external_failed_cell_confirmed=True))
        result=FunctionalResult(FunctionalAssessment.ADEQUATE,function_reference="synthetic function")
        c=project_analytical_conclusion(record,diagnostics=report,functional=result)
        self.assertTrue(c.additional_diagnostics_needed)
        self.assertEqual(c.functional.effect,UsefulEffect.UNKNOWN)
        with self.assertRaises(ValueError):
            FunctionalResult(effect=UsefulEffect.INSUFFICIENT)
