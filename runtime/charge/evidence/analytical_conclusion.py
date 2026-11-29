"""Shared read-only analysis contract: project existing observations, never infer chemistry."""
from __future__ import annotations
from dataclasses import dataclass, replace
import math
from typing import TYPE_CHECKING
from runtime.charge.evidence.service_assessment import FunctionalResult
from signal_analyzer import SignalAnalysis, SignalEvent
from runtime.charge.evidence.relaxation import RelaxationObservation
from runtime.charge.evidence.manual_delta import ManualDeltaEvidenceResult
from recovery_session import RecoveryTracePoint

if TYPE_CHECKING:
    from battery_registry import RecoveryCycleEvidence
    from runtime.diagnostics.fault_context import BatteryFaultAssessment
    from runtime.diagnostics.models import BatteryDiagnosticReport
    from recovery_shadow import ShadowRecoveryRecord


@dataclass(frozen=True)
class AnalyticalConclusion:
    session_id: str | None
    battery_id: str | None
    observation: RecoveryTracePoint
    output_on: bool | None
    signals: SignalAnalysis | None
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
    source: str = "automatic"
    relaxation: RelaxationObservation | None = None
    operator_delta: ManualDeltaEvidenceResult | None = None


def project_analytical_conclusion(record: ShadowRecoveryRecord, *,
                                  session_id=None,battery_id=None,output_on=None,
                                  history=None,diagnostics=None,native_fresh=None,
                                  comparable_window=None,functional=None):
    """No extra samples, clocks or scoring; unqualified facts remain unknown.

    The historical relaxation fields in history are descriptive; they do
    not prove verified OFF, comparable rest or capacity recovery.
    """
    return project_observation(
        record.point, signals=record.analysis, session_id=session_id,
        battery_id=battery_id, output_on=output_on, history=history,
        diagnostics=diagnostics, native_fresh=native_fresh,
        comparable_window=comparable_window, functional=functional)


def project_observation(point: RecoveryTracePoint, *, signals=None,
                        session_id=None,battery_id=None,output_on=None,
                        history=None,diagnostics=None,native_fresh=None,
                        comparable_window=None,functional=None,
                        source="automatic",extra_limitations=()):
    """Project the same contract even when no qualified signal window exists."""
    sample=signals.sample if signals is not None else point
    valid = ((signals is None or not signals.has(SignalEvent.TELEMETRY_INVALID))
             and all(type(x) in (int,float) and math.isfinite(x)
                     for x in (sample.timestamp_s,sample.voltage_v,sample.current_a,sample.temp_c,
                               point.timestamp_s,point.voltage_v,point.current_a,point.temp_c))
             and sample.voltage_v>0 and sample.current_a>=0
             and point.voltage_v>0 and point.current_a>=0)
    if not valid or native_fresh is not True or output_on is not True:
        comparable_window = None
    limitations = ["signal_features_not_functional_or_chemical_proof",
                   "historical_relaxation_not_qualified"]
    limitations.extend(extra_limitations)
    if signals is None:
        limitations.append("signal_analysis_unavailable")
        comparable_window = None
    if native_fresh is not True:
        limitations.append("native_freshness_unestablished")
    if comparable_window is not True:
        limitations.append("window_comparability_unestablished")
    if diagnostics is None:
        limitations.append("diagnostic_report_unavailable")
    if functional is None:
        limitations.append("functional_comparison_unavailable")
    diagnostic_need=_diagnostic_need(diagnostics)
    return AnalyticalConclusion(
        session_id,battery_id,point,output_on,signals,history,
        diagnostics,valid,native_fresh,comparable_window,functional or FunctionalResult(),
        tuple(limitations),diagnostic_need,source)

def conclusion_metadata(conclusion: AnalyticalConclusion) -> dict:
    """Only the evidence-quality and assessment projection; raw signals and
    history already have existing trace fields and are not recorded twice."""
    from dataclasses import asdict
    return {
        "operator_delta": asdict(conclusion.operator_delta) if conclusion.operator_delta is not None else None,
        "relaxation": asdict(conclusion.relaxation) if conclusion.relaxation is not None else None,
        "source": conclusion.source,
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


def _diagnostic_need(diagnostics):
    authority=getattr(diagnostics,"authority",None)
    authority=getattr(authority,"authority",authority)
    diagnostic_need=(True if getattr(authority,"value",None) in
                     {"verify_before_hv","block_automatic_hv","hard_stop"} else None)
    return diagnostic_need


def with_diagnostic_report(conclusion, diagnostics):
    """Attach the result already computed by the live diagnostics owner."""
    limitations=tuple(x for x in conclusion.limitations if x!="diagnostic_report_unavailable")
    if diagnostics is None:
        limitations+=("diagnostic_report_unavailable",)
    return replace(conclusion,diagnostics=diagnostics,limitations=limitations,
                   additional_diagnostics_needed=_diagnostic_need(diagnostics))
