"""Non-actuating service disposition for the canonical START preflight.

The independent safety and STOP owners remain authoritative. A current,
independently evidenced USE or STOP recommendation must not silently become
an energized START. UNKNOWN keeps legacy ordinary-charge admission unchanged.
"""
from __future__ import annotations

from runtime.charge.evidence.service_assessment import ServiceAssessment, ServiceStrategy


def no_start_service_reason(assessment: ServiceAssessment) -> str | None:
    if not isinstance(assessment, ServiceAssessment):
        raise ValueError("typed battery assessment required")
    if assessment.strategy is ServiceStrategy.STOP:
        return "service_independent_defect_stop"
    if assessment.strategy is ServiceStrategy.USE:
        return "service_no_intervention_needed"
    return None
