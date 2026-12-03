"""D14 conservative paired-capacity uncertainty: observation, not causation.

No universal electrochemical threshold. Only explicit independent reviewed
measurement uncertainty and practical equivalence margins can support a
statement about an observed change in available Ah. This does NOT establish
the causal effectiveness, durability or functional adequacy of treatment.
"""
from __future__ import annotations

from math import isfinite


def assess_capacity_difference(before_ah,after_ah,*,first_uncertainty_ah,
                               second_uncertainty_ah,minimum_gain_ah,
                               minimum_relevant_loss_ah):
    values=(before_ah,after_ah,first_uncertainty_ah,
            second_uncertainty_ah,minimum_gain_ah,minimum_relevant_loss_ah)
    if any(type(x) not in (int,float) or not isfinite(x) or x<=0
           for x in values):
        return {"status":"UNCERTAINTY_OR_CRITERIA_NOT_REVIEWED",
                "causal_recovery_proven":False}
    change=float(after_ah-before_ah)
    error=float(first_uncertainty_ah+second_uncertainty_ah)
    low=change-error
    high=change+error
    if low>minimum_gain_ah:
        status="OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND"
    elif high<-minimum_relevant_loss_ah:
        status="OBSERVED_LOSS_EXCEEDS_REVIEWED_BAND"
    elif low>=-minimum_relevant_loss_ah and high<=minimum_gain_ah:
        status="OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND"
    else:
        status="OBSERVED_CHANGE_INDETERMINATE"
    return {
        "status":status,
        "change_ah":change,
        "lower_bound_ah":low,
        "upper_bound_ah":high,
        "first_absolute_uncertainty_ah":float(first_uncertainty_ah),
        "second_absolute_uncertainty_ah":float(second_uncertainty_ah),
        "minimum_practical_gain_ah":float(minimum_gain_ah),
        "minimum_relevant_loss_ah":float(minimum_relevant_loss_ah),
        "causal_recovery_proven":False,
        "functional_sufficiency_proven":False,
        "long_term_retention_proven":False,
    }


__all__=["assess_capacity_difference"]
