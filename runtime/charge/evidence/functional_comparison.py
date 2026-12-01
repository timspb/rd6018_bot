"""D08/D18 functional comparison: independent matched observations, never I(t).

A measured pre/post change is not proof that DESULF removed PbSO4. The owner
must provide protocol-specific usable-function thresholds and uncertainty;
the module does not invent them from nominal Ah, input Ah/Wh, Imin, SG, Ri,
CCA estimates or an incomplete discharge. No device, timer, database or
actuator dependency. Post-treatment comparisons cannot certify success
during a still-running treatment.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, Mapping


class FunctionalMetric(str, Enum):
    AVAILABLE_CAPACITY_AH = "available_capacity_ah"
    MATCHED_START_LOAD_VOLTAGE_V = "matched_start_load_voltage_v"
    RESERVE_DURATION_S = "reserve_duration_s"


@dataclass(frozen=True)
class FunctionalMeasurement:
    battery_id: str
    metric: FunctionalMetric
    value: float
    uncertainty: float
    measured_at_s: float
    evidence_reference: str
    method_reference: str
    preparation_protocol_reference: str
    temperature_c: float
    protocol_qualified: bool
    # Absent in pre-2026-12-01 persisted reviews: default fail-closed rather
    # than grandfather unknown-SOC discharge into 'full Qout' reports.
    capacity_preparation_reviewed: bool = False
    charge_preparation_reference: str = ""
    rest_preparation_reference: str = ""
    preparation_completed_at_s: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.metric, FunctionalMetric):
            raise ValueError("functional_metric_invalid")
        for name in ("battery_id", "evidence_reference", "method_reference",
                     "preparation_protocol_reference"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + "_required")
        for name in ("value", "uncertainty", "measured_at_s", "temperature_c"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(name + "_invalid")
        if self.value < 0 or self.uncertainty < 0 or self.measured_at_s <= 0:
            raise ValueError("functional_observation_bounds_invalid")
        if (type(self.protocol_qualified) is not bool
                or type(self.capacity_preparation_reviewed) is not bool):
            raise ValueError("functional_protocol_qualification_invalid")
        if self.capacity_preparation_reviewed:
            if (self.metric is not FunctionalMetric.AVAILABLE_CAPACITY_AH
                    or type(self.preparation_completed_at_s) not in (int,float)
                    or not math.isfinite(self.preparation_completed_at_s)
                    or not 0 < self.preparation_completed_at_s < self.measured_at_s
                    or any(not isinstance(ref,str) or not ref.strip()
                           for ref in (self.charge_preparation_reference,
                                       self.rest_preparation_reference))):
                raise ValueError("capacity_preparation_charged_and_rest_witness_invalid")


@dataclass(frozen=True)
class ReviewedFunctionalComparison:
    before: FunctionalMeasurement
    after: FunctionalMeasurement
    treatment_completed_at_s: float
    treatment_reference: str
    review_reference: str
    minimum_meaningful_gain: float
    required_usable_value: float | None
    max_temperature_difference_c: float

    def __post_init__(self) -> None:
        if not isinstance(self.before, FunctionalMeasurement) or not isinstance(
            self.after, FunctionalMeasurement
        ):
            raise ValueError("functional_comparison_measurements_required")
        for name in ("treatment_reference", "review_reference"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(name + "_required")
        for name in ("treatment_completed_at_s", "minimum_meaningful_gain",
                     "max_temperature_difference_c"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(name + "_invalid")
        if (self.treatment_completed_at_s <= 0 or self.minimum_meaningful_gain <= 0
                or self.max_temperature_difference_c < 0):
            raise ValueError("functional_review_bounds_invalid")
        if self.required_usable_value is not None:
            val = self.required_usable_value
            if type(val) not in (int, float) or not math.isfinite(val) or val <= 0:
                raise ValueError("required_usable_value_invalid")


@dataclass(frozen=True)
class FunctionalComparisonAssessment:
    comparable: bool
    reason: str
    functional: Any
    gain_lower: float | None = None
    gain_upper: float | None = None
    effect_is_causal_proof: bool = False

    def metadata(self) -> dict[str, Any]:
        return {
            "comparable": self.comparable,
            "reason": self.reason,
            "function": self.functional.function.value,
            "effect": self.functional.effect.value,
            "function_reference": self.functional.function_reference,
            "effect_reference": self.functional.effect_reference,
            "gain_lower": self.gain_lower,
            "gain_upper": self.gain_upper,
            "effect_is_causal_proof": False,
            "actuator_authority": False,
        }


def assess_functional_comparison(
    reviewed: ReviewedFunctionalComparison,
) -> FunctionalComparisonAssessment:
    """Interval comparison only after a completed treatment and matched tests.

    Uses conservative independent uncertainty bounds. No statistical
    confidence, causal claim, inferred SOH or automatically selected
    numerical target. More test data is not required when adequate service
    function has already been established independently.
    """
    from runtime.charge.evidence.service_assessment import (
        FunctionalAssessment, FunctionalResult, UsefulEffect,
    )
    blank = FunctionalResult()
    if not isinstance(reviewed, ReviewedFunctionalComparison):
        return FunctionalComparisonAssessment(False, "reviewed_comparison_missing", blank)
    a, b = reviewed.before, reviewed.after
    if a.battery_id != b.battery_id:
        return FunctionalComparisonAssessment(False, "battery_identity_mismatch", blank)
    if a.metric is not b.metric:
        return FunctionalComparisonAssessment(False, "functional_metric_mismatch", blank)
    if a.metric is FunctionalMetric.AVAILABLE_CAPACITY_AH:
        if (a.capacity_preparation_reviewed is not True
                or b.capacity_preparation_reviewed is not True
                or not a.charge_preparation_reference
                or not b.charge_preparation_reference
                or not a.rest_preparation_reference
                or not b.rest_preparation_reference
                or a.preparation_completed_at_s is None
                or b.preparation_completed_at_s is None):
            return FunctionalComparisonAssessment(False,
                "capacity_requires_reviewed_charge_and_rest_before_both_tests",blank)
        if (not a.preparation_completed_at_s < a.measured_at_s
                < reviewed.treatment_completed_at_s
                < b.preparation_completed_at_s < b.measured_at_s):
            return FunctionalComparisonAssessment(False,
                "capacity_preparation_treatment_chronology_invalid",blank)
        if (len({a.charge_preparation_reference,b.charge_preparation_reference})!=2
                or len({a.rest_preparation_reference,b.rest_preparation_reference})!=2):
            return FunctionalComparisonAssessment(False,
                "capacity_requires_distinct_preparation_sessions",blank)
    if a.method_reference != b.method_reference:
        return FunctionalComparisonAssessment(False, "test_protocol_mismatch", blank)
    if a.preparation_protocol_reference != b.preparation_protocol_reference:
        return FunctionalComparisonAssessment(False, "preparation_protocol_mismatch", blank)
    if a.evidence_reference == b.evidence_reference:
        return FunctionalComparisonAssessment(False, "independent_observations_required", blank)
    if a.protocol_qualified is not True or b.protocol_qualified is not True:
        return FunctionalComparisonAssessment(False, "measurement_qualification_missing", blank)
    if not (a.measured_at_s < reviewed.treatment_completed_at_s < b.measured_at_s):
        return FunctionalComparisonAssessment(False, "treatment_temporal_order_invalid", blank)
    if abs(a.temperature_c - b.temperature_c) > reviewed.max_temperature_difference_c:
        return FunctionalComparisonAssessment(False, "temperature_not_comparable", blank)

    lower_a, upper_a = max(0.0, a.value - a.uncertainty), a.value + a.uncertainty
    lower_b, upper_b = max(0.0, b.value - b.uncertainty), b.value + b.uncertainty
    gain_min, gain_max = lower_b - upper_a, upper_b - lower_a
    fn = FunctionalAssessment.UNKNOWN
    fn_ref = ""
    if reviewed.required_usable_value is not None:
        if lower_b >= reviewed.required_usable_value:
            fn = FunctionalAssessment.ADEQUATE
        elif upper_b < reviewed.required_usable_value:
            fn = FunctionalAssessment.INSUFFICIENT
        if fn is not FunctionalAssessment.UNKNOWN:
            fn_ref = f"{reviewed.review_reference}:{b.evidence_reference}"

    if gain_max < 0:
        effect = UsefulEffect.WORSENED
    elif gain_max < reviewed.minimum_meaningful_gain:
        effect = UsefulEffect.INSUFFICIENT
    elif gain_min >= reviewed.minimum_meaningful_gain:
        effect = UsefulEffect.SUPPORTED
    else:
        effect = UsefulEffect.UNKNOWN
    ref = (f"{reviewed.review_reference}:{a.evidence_reference}:{b.evidence_reference}"
           if effect is not UsefulEffect.UNKNOWN else "")
    result = FunctionalResult(
        function=fn, effect=effect,
        function_reference=fn_ref, effect_reference=ref,
    )
    return FunctionalComparisonAssessment(
        True, "comparable_independent_function_not_chemical_or_causal_proof",
        result, gain_min, gain_max)


def functional_comparison_from_document(raw: Mapping[str, Any]) -> ReviewedFunctionalComparison:
    """Decode explicit review evidence, never infer from old registry columns."""
    if not isinstance(raw, Mapping):
        raise ValueError("functional_comparison_document_invalid")
    try:
        fields = dict(raw)
        for key in ("before", "after"):
            sample = dict(fields[key])
            sample["metric"] = FunctionalMetric(sample["metric"])
            fields[key] = FunctionalMeasurement(**sample)
        return ReviewedFunctionalComparison(**fields)
    except (TypeError, ValueError, KeyError, AttributeError) as exc:
        raise ValueError("functional_comparison_document_invalid") from exc
