"""Compatibility API for the canonical diagnostic package."""
from runtime.diagnostics.models import DiagnosticAuthority, DiagnosticHypothesis, DiagnosticLevel
from runtime.diagnostics.fault_context import BatteryFaultContext, BatteryFaultAssessment, HypothesisEvidence
from runtime.diagnostics.fault_findings import LEVEL_THRESHOLDS
from runtime.diagnostics.engine import BatteryDiagnosticsEngine


def assess_battery_fault(context: BatteryFaultContext) -> BatteryFaultAssessment:
    return BatteryDiagnosticsEngine().evaluate_context(context)
