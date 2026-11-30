"""Describe independent pre/post function without misusing it as live DESULF proof.

A review can carry a completed PRIOR treatment. Its matched measurements
are valid for that treatment, not automatically for an ON exposure now.
No hardware, clock, persistence or additional analysis owner.
"""
from __future__ import annotations

from runtime.charge.evidence.functional_comparison import (
    ReviewedFunctionalComparison, assess_functional_comparison,
)


def project_reviewed_desulf_outcome(evidence, *, battery_id: str) -> dict:
    pair = getattr(evidence, "functional_comparison", None)
    if pair is None:
        return {
            "status": "NOT_MEASURED",
            "reason": "independent_pre_post_pair_missing",
            "effect": "UNKNOWN",
            "function": "UNKNOWN",
            "historical_treatment_only": True,
            "usable_for_current_active_exposure": False,
            "independent_rest_comparable": False,
            "may_actuate": False,
        }
    if (not isinstance(pair, ReviewedFunctionalComparison)
            or pair.before.battery_id != battery_id
            or pair.after.battery_id != battery_id):
        return {
            "status": "INCOMPARABLE",
            "reason": "functional_pair_battery_mismatch",
            "effect": "UNKNOWN",
            "function": "UNKNOWN",
            "historical_treatment_only": True,
            "usable_for_current_active_exposure": False,
            "independent_rest_comparable": False,
            "may_actuate": False,
        }
    assessed = assess_functional_comparison(pair)
    return {
        "status": "COMPARABLE" if assessed.comparable else "INCOMPARABLE",
        "reason": assessed.reason,
        "effect": assessed.functional.effect.value,
        "function": assessed.functional.function.value,
        "functional_reference": assessed.functional.function_reference,
        "effect_reference": assessed.functional.effect_reference,
        "gain_lower": assessed.gain_lower,
        "gain_upper": assessed.gain_upper,
        "historical_treatment_only": True,
        "usable_for_current_active_exposure": False,
        "independent_rest_comparable": False,
        "may_actuate": False,
    }


__all__ = ["project_reviewed_desulf_outcome"]
