"""D18/BW600: append independently completed before/after capacity to service.

Uses the ONE existing service-review writer and review concurrency checks;
does not create physical load authority or treat the BW600 endpoint as OFF.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

from runtime.discharge.capacity_evidence import (
    IndependentCapacityReview, CapacityEvidenceStatus,
    reviewed_discharge_capacity,
)
from runtime.discharge.offline_monitor import DischargeTick
from runtime.charge.evidence.functional_comparison import (
    ReviewedFunctionalComparison,assess_functional_comparison,
)
from application.service_functional_pair_record import (
    OperatorPairReceipt,append_operator_functional_pair,
)


@dataclass(frozen=True)
class CapacityPairReview:
    treatment_completed_at_s: float
    treatment_reference: str
    review_reference: str
    minimum_meaningful_gain_ah: float
    required_usable_capacity_ah: float | None
    max_temperature_difference_c: float


async def record_reviewed_capacity_pair(
    *, before: DischargeTick, before_review: IndependentCapacityReview,
    after: DischargeTick, after_review: IndependentCapacityReview,
    comparison: CapacityPairReview, reviewed_at_s: float,
    registry: Any = None,
) -> OperatorPairReceipt:
    """Only independent full-protocol physical-OFF CAPACITY may reach the DB.

    Existing append-only SQLite writer keeps operator danger/charge need and
    prevents old Native RECOVERY reviewed budgets being repinned. No C20,
    SOH, CCA or chemistry-specific parameters are inferred here.
    """
    if not isinstance(comparison,CapacityPairReview):
        raise ValueError("capacity_pair_review_required")
    if (type(reviewed_at_s) not in (int,float)
            or not isfinite(reviewed_at_s) or reviewed_at_s<=0):
        raise ValueError("capacity_pair_review_timestamp_invalid")
    first=reviewed_discharge_capacity(before,before_review)
    second=reviewed_discharge_capacity(after,after_review)
    if (first.status is not CapacityEvidenceStatus.QUALIFIED
            or second.status is not CapacityEvidenceStatus.QUALIFIED
            or first.measurement is None or second.measurement is None):
        raise ValueError("capacity_pair_requires_two_independently_finalised_full_discharge_tests")
    if (before.attempt.session_id==after.attempt.session_id
            or before_review.observation_reference==after_review.observation_reference
            or before_review.charge_preparation_reference==after_review.charge_preparation_reference
            or before_review.preparation_rest_reference==after_review.preparation_rest_reference):
        raise ValueError("capacity_pair_requires_distinct_sessions_and_witnesses")
    if before.attempt.program != after.attempt.program:
        raise ValueError("capacity_pair_requires_exact_same_reviewed_discharge_program")
    if not (before_review.preparation_completed_at_s
            < before_review.completed_at_s
            < comparison.treatment_completed_at_s
            < after_review.preparation_completed_at_s
            < after_review.completed_at_s):
        raise ValueError("capacity_pair_requires_prepare_baseline_then_treat_then_prepare_again")
    if (first.measurement.measured_at_s>reviewed_at_s
            or second.measurement.measured_at_s>reviewed_at_s):
        raise ValueError("capacity_pair_future_observation")
    pair=ReviewedFunctionalComparison(
        before=first.measurement,after=second.measurement,
        treatment_completed_at_s=comparison.treatment_completed_at_s,
        treatment_reference=comparison.treatment_reference,
        review_reference=comparison.review_reference,
        minimum_meaningful_gain=comparison.minimum_meaningful_gain_ah,
        required_usable_value=comparison.required_usable_capacity_ah,
        max_temperature_difference_c=comparison.max_temperature_difference_c,
    )
    assessed=assess_functional_comparison(pair)
    if not assessed.comparable:
        raise ValueError("capacity_pair_not_comparable:"+assessed.reason)
    return await append_operator_functional_pair(
        pair=pair,reviewed_at=reviewed_at_s,registry=registry)


__all__=["CapacityPairReview","record_reviewed_capacity_pair"]
