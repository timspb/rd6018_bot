"""Established live diagnostic policy is distinct from shadow Safety evidence."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import battery_diagnostics as legacy_measurements
import battery_fault_engine as legacy_fault
from runtime.diagnostics import (
    BatteryDiagnosticsEngine, BatteryFaultContext, DiagnosticAuthority,
    DiagnosticHypothesis, DiagnosticLevel, BatteryDiagnosticEvidence,
)
from runtime.diagnostics.fault_findings import assess_context_findings
from runtime.diagnostics.authority import determine_context_authority
from runtime.charge.diagnostics import (
    initialize_battery_fault_state, update_diagnostic_context,
    diagnostic_hv_veto,
)
from runtime.charge.decisions import AuthorityAction, AuthorityDecision


class DiagnosticConsolidationTests(unittest.TestCase):
    def test_legacy_enums_are_aliases_not_parallel_types(self):
        self.assertIs(legacy_measurements.DiagnosticHypothesis,DiagnosticHypothesis)
        self.assertIs(legacy_measurements.DiagnosticLevel,DiagnosticLevel)
        self.assertIs(legacy_fault.DiagnosticAuthority,DiagnosticAuthority)
        self.assertIs(legacy_fault.BatteryFaultContext,BatteryFaultContext)

    def test_live_owner_scores_once_and_reuses_report(self):
        host=SimpleNamespace()
        with patch("runtime.diagnostics.engine.assess_context_findings",
                   wraps=assess_context_findings) as score:
            initialize_battery_fault_state(host)
            self.assertEqual(score.call_count,1)
            result=update_diagnostic_context(host,external_failed_cell_confirmed=True)
            self.assertEqual(score.call_count,2)
            self.assertIs(host._diagnostic_assessment,result)
            for action in (AuthorityAction.ENTER_DESULFATION,AuthorityAction.ENTER_MIX):
                decision=diagnostic_hv_veto(host,AuthorityDecision(action,"fixture"))
                self.assertEqual(decision.action,AuthorityAction.STOP_AND_DIAGNOSE)
            self.assertEqual(score.call_count,2)

    def test_context_and_shadow_authorities_are_not_interchangeable(self):
        context=BatteryFaultContext(external_failed_cell_confirmed=True)
        engine=BatteryDiagnosticsEngine()
        findings=assess_context_findings(context)
        self.assertFalse(hasattr(findings,"authority"))
        decision=determine_context_authority(findings,external_failed_cell_confirmed=True)
        live=engine.evaluate_context(context)
        shadow=engine.evaluate(BatteryDiagnosticEvidence(
            cell_fault_confirmed=True,evidence_ids=("explicit-evidence",)))
        self.assertEqual(live.authority,decision.authority)
        self.assertIs(live.authority,DiagnosticAuthority.BLOCK_AUTOMATIC_HV)
        self.assertIs(shadow.authority.authority,DiagnosticAuthority.HARD_STOP)
        self.assertEqual(live,legacy_fault.assess_battery_fault(context))

    def test_unknown_and_counterevidence_preserve_live_semantics(self):
        engine=BatteryDiagnosticsEngine()
        unknown=engine.evaluate_context(BatteryFaultContext())
        self.assertTrue(all(not x.reasons for x in unknown.hypotheses.values()))
        self.assertFalse(unknown.independent_cell_fault_classes)
        self.assertIs(unknown.authority,DiagnosticAuthority.ALLOW)
        base=BatteryFaultContext(rested_ocv_v=10.5,fully_charged_before_rest=True,
                                 battery_isolated_during_rest=True)
        probable=engine.evaluate_context(base)
        contradicted=engine.evaluate_context(replace(base,charger_path_suspected=True))
        self.assertIs(probable.authority,DiagnosticAuthority.VERIFY_BEFORE_HV)
        self.assertLess(contradicted.evidence(DiagnosticHypothesis.CELL_FAULT).score,
                        probable.evidence(DiagnosticHypothesis.CELL_FAULT).score)
        self.assertIn("counterevidence_charger_path",
                      contradicted.evidence(DiagnosticHypothesis.CELL_FAULT).reasons)
