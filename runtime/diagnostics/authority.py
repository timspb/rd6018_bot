"""Pure mapping from diagnostic findings to authority."""

from __future__ import annotations

from .fault_context import FaultFindings
from .models import (
    DiagnosticAuthority,
    DiagnosticDecision,
    DiagnosticHypothesis,
    DiagnosticLevel,
    HypothesisAssessment,
)


def determine_authority(
    hypotheses: tuple[HypothesisAssessment, ...],
    *,
    cell_fault_confirmed: bool = False,
) -> DiagnosticDecision:
    """Map explicit evidence to authority; do not issue a stop command."""
    if cell_fault_confirmed:
        return DiagnosticDecision(
            DiagnosticAuthority.HARD_STOP,
            ("cell_fault_confirmed",),
            DiagnosticHypothesis.CELL_FAULT.value,
        )
    cell = next((item for item in hypotheses if item.hypothesis is DiagnosticHypothesis.CELL_FAULT), None)
    thermal = next((item for item in hypotheses if item.hypothesis is DiagnosticHypothesis.THERMAL_ABNORMALITY), None)
    if cell and cell.level is DiagnosticLevel.HIGH:
        return DiagnosticDecision(DiagnosticAuthority.BLOCK_AUTOMATIC_HV, ("cell_fault_high_confidence",), cell.hypothesis.value)
    if (cell and cell.level in {DiagnosticLevel.PROBABLE, DiagnosticLevel.HIGH}) or (thermal and thermal.level in {DiagnosticLevel.PROBABLE, DiagnosticLevel.HIGH}):
        return DiagnosticDecision(DiagnosticAuthority.VERIFY_BEFORE_HV, ("fault_requires_verification",), (cell or thermal).hypothesis.value)
    return DiagnosticDecision(DiagnosticAuthority.ALLOW)


def determine_context_authority(findings: FaultFindings, *, external_failed_cell_confirmed: bool) -> DiagnosticDecision:
    """Established live Pb authority; never promote a diagnostic inference to HARD_STOP.

    The separate explicit-evidence shadow contract above remains distinct.
    Independent Safety owns physical trips and emergency action.
    """
    cell = findings.hypotheses[DiagnosticHypothesis.CELL_FAULT]
    thermal = findings.hypotheses[DiagnosticHypothesis.THERMAL_ABNORMALITY]
    authority = DiagnosticAuthority.ALLOW
    authority_reasons: list[str] = []

    if external_failed_cell_confirmed:
        authority = DiagnosticAuthority.BLOCK_AUTOMATIC_HV
        authority_reasons.append("failed_cell_confirmed_externally")
    elif (
        cell.score >= 80
        and len(findings.independent_cell_fault_classes) >= 2
        and (
            "rested_ocv" in findings.independent_cell_fault_classes
            or "persistent_sg" in findings.independent_cell_fault_classes
            or "load_test" in findings.independent_cell_fault_classes
        )
    ):
        authority = DiagnosticAuthority.BLOCK_AUTOMATIC_HV
        authority_reasons.append("multi_signal_cell_fault_high_confidence")
    elif (
        cell.level in {DiagnosticLevel.PROBABLE, DiagnosticLevel.HIGH}
        or thermal.level in {DiagnosticLevel.PROBABLE, DiagnosticLevel.HIGH}
    ):
        authority = DiagnosticAuthority.VERIFY_BEFORE_HV
        authority_reasons.append("fault_evidence_requires_verification_before_hv")

    # HARD_STOP is intentionally never produced from inference. Immediate unsafe U/I/T
    # and protection trips belong to the independent hard-safety layer.
    return DiagnosticDecision(authority, tuple(authority_reasons))
