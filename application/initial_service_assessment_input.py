"""Strict, non-actuating operator input for a pre-START battery assessment.

These entries are attributed expert observations with external references;
they do not constitute a measurement, an automatic diagnosis or START authority.
"""
from __future__ import annotations

from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence,
)


def parse_initial_service_review(text: str) -> tuple[str, ServiceReviewEvidence]:
    """ID | function | charge-needed | defect | function-ref | charge-ref | defect-ref."""
    fields = tuple(part.strip() for part in text.split("|"))
    if len(fields) != 7:
        raise ValueError("expected ID | adequate/insufficient/unknown | yes/no/unknown | danger/clear/unknown | function_ref | charge_ref | defect_ref")
    battery_id, function, charge, defect, function_ref, charge_ref, defect_ref = fields
    if not battery_id or len(battery_id) > 120:
        raise ValueError("registered battery ID required")
    if function not in {"adequate", "insufficient", "unknown"}:
        raise ValueError("function must be adequate, insufficient or unknown")
    needs = {"yes": True, "no": False, "unknown": None}
    defects = {"danger": True, "clear": False, "unknown": None}
    if charge not in needs or defect not in defects:
        raise ValueError("charge need and defect must be explicit or unknown")
    function_ref = "" if function_ref == "-" else function_ref
    charge_ref = "" if charge_ref == "-" else charge_ref
    defect_ref = "" if defect_ref == "-" else defect_ref
    if any(len(value) > 512 for value in (function_ref, charge_ref, defect_ref)):
        raise ValueError("reference too long")
    evidence = ServiceReviewEvidence(
        function=FunctionalAssessment(function.upper()),
        history_kind="unknown",
        dangerous_defect=defects[defect],
        function_reference=function_ref,
        defect_reference=defect_ref,
        ordinary_charge_needed=needs[charge],
        charge_need_reference=charge_ref,
    )
    return battery_id, evidence
