"""Strict, non-actuating operator text input for a completed paired function test.

Syntax (eleven | separated fields):
ID | metric | method-ref | preparation-ref |
pre(value,uncertainty,ISO8601,time-temp,ref,qualified) |
post(value,uncertainty,ISO8601,temp,ref,qualified) |
treatment-end(ISO8601,ref) | reviewed_min_gain | service_min_or_dash |
reviewed_max_temp_difference | review-ref

Each non-capacity sample has SIX comma-separated fields. A capacity pair
requires NINE per sample: value, uncertainty, ISO timestamp, temperature C,
independent measurement ref, yes/no protocol qualification, independent full
charge ref, independent rest ref, ISO time of completed charge+rest. The
legacy six-field capacity report is NOT a full-charge baseline.

Only metric names known to the scientific library are allowed. Any
comparison classified not comparable is refused rather than admitted as
functional proof. No added experiment, numeric preset or actuator.
"""
from __future__ import annotations

from datetime import datetime
import math

from runtime.charge.evidence.functional_comparison import (
    FunctionalMeasurement, FunctionalMetric, ReviewedFunctionalComparison,
    assess_functional_comparison,
)

MAX_COMMAND_LENGTH = 3400


def _ref(raw: str, label: str) -> str:
    value = raw.strip()
    if not value or value == "-" or len(value) > 240 or any(
        char in value for char in ("|", "\n", "\r")
    ):
        raise ValueError(f"{label}_reference_invalid")
    return value


def _number(raw: str, label: str) -> float:
    try:
        result = float(raw.strip())
    except (TypeError, ValueError):
        raise ValueError(f"{label}_not_numeric") from None
    if not math.isfinite(result):
        raise ValueError(f"{label}_not_finite")
    return result


def _instant(raw: str, label: str) -> float:
    try:
        source = raw.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(source)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone required")
        result = parsed.timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        raise ValueError(f"{label}_requires_iso8601_with_timezone") from None
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{label}_timestamp_invalid")
    return result


def parse_functional_pair_input(text: str, *, now_s: float
                                ) -> ReviewedFunctionalComparison:
    """Parse an explicit completed, comparable, independently referenced pair."""
    if not isinstance(text, str) or len(text) > MAX_COMMAND_LENGTH:
        raise ValueError("functional_pair_input_length_invalid")
    fields = tuple(piece.strip() for piece in text.split("|"))
    if len(fields) != 11:
        raise ValueError("functional_pair_requires_11_pipe_fields")
    (battery_id, metric_name, method_raw, prep_raw, before_raw, after_raw,
     treatment_raw, min_gain_raw, usability_raw, max_temp_raw, review_raw) = fields
    if not battery_id or len(battery_id) > 120:
        raise ValueError("functional_pair_battery_id_invalid")
    try:
        metric = FunctionalMetric(metric_name)
    except ValueError:
        raise ValueError("functional_pair_metric_invalid") from None
    method_ref = _ref(method_raw, "method")
    prep_ref = _ref(prep_raw, "preparation")
    review_ref = _ref(review_raw, "review")

    def sample(raw: str, label: str) -> FunctionalMeasurement:
        parts = tuple(value.strip() for value in raw.split(","))
        if metric is FunctionalMetric.AVAILABLE_CAPACITY_AH:
            if len(parts) != 9:
                raise ValueError(f"{label}_capacity_requires_full_charge_rest_witnesses")
            (measured,uncert,instant,temperature,evidence_ref,qualified,
             charge_ref,rest_ref,preparation_completed) = parts
        else:
            if len(parts) != 6:
                raise ValueError(f"{label}_requires_6_comma_fields")
            measured, uncert, instant, temperature, evidence_ref, qualified = parts
        if qualified not in {"yes", "no"}:
            raise ValueError(f"{label}_qualification_must_be_yes_or_no")
        return FunctionalMeasurement(
            battery_id=battery_id,
            metric=metric,
            value=_number(measured, label + "_value"),
            uncertainty=_number(uncert, label + "_uncertainty"),
            measured_at_s=_instant(instant, label),
            evidence_reference=_ref(evidence_ref, label),
            method_reference=method_ref,
            preparation_protocol_reference=prep_ref,
            temperature_c=_number(temperature, label + "_temperature"),
            protocol_qualified=(qualified == "yes"),
            capacity_preparation_reviewed=(
                metric is FunctionalMetric.AVAILABLE_CAPACITY_AH),
            charge_preparation_reference=(
                _ref(charge_ref,label+"_full_charge")
                if metric is FunctionalMetric.AVAILABLE_CAPACITY_AH else ""),
            rest_preparation_reference=(
                _ref(rest_ref,label+"_rest")
                if metric is FunctionalMetric.AVAILABLE_CAPACITY_AH else ""),
            preparation_completed_at_s=(
                _instant(preparation_completed,label+"_preparation")
                if metric is FunctionalMetric.AVAILABLE_CAPACITY_AH else None),
        )

    end = tuple(part.strip() for part in treatment_raw.split(","))
    if len(end) != 2:
        raise ValueError("treatment_end_requires_time_and_reference")
    pair = ReviewedFunctionalComparison(
        before=sample(before_raw, "before"),
        after=sample(after_raw, "after"),
        treatment_completed_at_s=_instant(end[0], "treatment"),
        treatment_reference=_ref(end[1], "treatment"),
        review_reference=review_ref,
        minimum_meaningful_gain=_number(min_gain_raw, "minimum_meaningful_gain"),
        required_usable_value=(None if usability_raw == "-"
                               else _number(usability_raw, "required_usable_value")),
        max_temperature_difference_c=_number(max_temp_raw, "max_temperature_difference"),
    )
    if type(now_s) not in (int, float) or not math.isfinite(now_s) or now_s <= 0:
        raise ValueError("functional_pair_current_time_invalid")
    if pair.after.measured_at_s > now_s or pair.treatment_completed_at_s > now_s:
        raise ValueError("functional_pair_future_observation")
    assessment = assess_functional_comparison(pair)
    if not assessment.comparable:
        raise ValueError("functional_pair_not_comparable:" + assessment.reason)
    return pair
