"""Shared read-only analysis contract: project existing observations, never infer chemistry."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import TYPE_CHECKING
from runtime.charge.evidence.service_assessment import FunctionalResult
from signal_analyzer import SignalAnalysis, SignalEvent
from recovery_session import RecoveryTracePoint

if TYPE_CHECKING:
    from battery_registry import RecoveryCycleEvidence
    from battery_fault_engine import BatteryFaultAssessment
    from runtime.diagnostics.models import BatteryDiagnosticReport
    from recovery_shadow import ShadowRecoveryRecord


@dataclass(frozen=True)
class AnalyticalConclusion:
    session_id: str | None
    battery_id: str | None
    observation: RecoveryTracePoint
    output_on: bool | None
    signals: SignalAnalysis
    history: RecoveryCycleEvidence | None
    # Legacy bank/SG owner and V3 diagnostics are distinct report types.
    # Until consolidated, neither report is manufactured from the other.
    diagnostics: BatteryFaultAssessment | BatteryDiagnosticReport | None
    sample_valid: bool
    native_fresh: bool | None
    comparable_window: bool | None
    functional: FunctionalResult
    limitations: tuple[str, ...]
    additional_diagnostics_needed: bool | None


def project_analytical_conclusion(record: ShadowRecoveryRecord, *,
                                  session_id=None,battery_id=None,output_on=None,
                                  history=None,diagnostics=None,native_fresh=None,
                                  comparable_window=None,functional=None):
    """No extra samples, clocks or scoring; unqualified facts remain unknown.

    The historical relaxation fields in history are descriptive; they do
    not prove verified OFF, comparable rest or capacity recovery.
    """
    sample=record.analysis.sample
    valid = (not record.analysis.has(SignalEvent.TELEMETRY_INVALID)
             and all(type(x) in (int,float) and math.isfinite(x)
                     for x in (sample.timestamp_s,sample.voltage_v,sample.current_a,sample.temp_c))
             and sample.voltage_v>0 and sample.current_a>=0)
    if not valid or native_fresh is not True or output_on is not True:
        comparable_window = None
    limitations = ["signal_features_not_functional_or_chemical_proof",
                   "historical_relaxation_not_qualified"]
    if native_fresh is not True:
        limitations.append("native_freshness_unestablished")
    if comparable_window is not True:
        limitations.append("window_comparability_unestablished")
    if diagnostics is None:
        limitations.append("diagnostic_report_unavailable")
    if functional is None:
        limitations.append("functional_comparison_unavailable")
    authority=getattr(diagnostics,"authority",None)
    authority=getattr(authority,"authority",authority)
    diagnostic_need=(True if getattr(authority,"value",None) in
                     {"verify_before_hv","block_automatic_hv","hard_stop"} else None)
    return AnalyticalConclusion(
        session_id,battery_id,record.point,output_on,record.analysis,history,
        diagnostics,valid,native_fresh,comparable_window,functional or FunctionalResult(),
        tuple(limitations),diagnostic_need)

def conclusion_metadata(conclusion: AnalyticalConclusion) -> dict:
    """Only the evidence-quality and assessment projection; raw signals and
    history already have existing trace fields and are not recorded twice."""
    return {
        "sample_valid": conclusion.sample_valid,
        "native_fresh": conclusion.native_fresh,
        "comparable_window": conclusion.comparable_window,
        "functional_assessment": conclusion.functional.function.value,
        "useful_effect": conclusion.functional.effect.value,
        "function_reference": conclusion.functional.function_reference,
        "effect_reference": conclusion.functional.effect_reference,
        "limitations": list(conclusion.limitations),
        "additional_diagnostics_needed": conclusion.additional_diagnostics_needed,
    }
