"""Independent diagnostic REST review after a specifically prepared charge.

The absence of current, Output OFF, or an arbitrary elapsed interval does not
by itself prove electrolyte relaxation, stable temperature or comparable
capacity-test starting conditions. This module is measurement-only.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from runtime.discharge.charge_preparation import ReviewedFullChargePreparation


@dataclass(frozen=True)
class ReviewedPostChargeRest:
    battery_id: str
    charge_session_reference: str
    rest_observation_reference: str
    independent_review_reference: str
    started_at_s: float
    completed_at_s: float
    model_rest_method_reference: str
    rest_method_qualified: bool
    comparable_starting_conditions_reviewed: bool
    physical_output_off_throughout_reviewed: bool

    def valid_for(self, charge: ReviewedFullChargePreparation) -> bool:
        refs=(self.charge_session_reference,self.rest_observation_reference,
              self.independent_review_reference,self.model_rest_method_reference)
        return (
            isinstance(charge,ReviewedFullChargePreparation)
            and charge.valid_for(self.battery_id)
            and self.battery_id == charge.battery_id
            and self.charge_session_reference == charge.charge_session_reference
            and all(isinstance(s,str) and s.strip()==s and s for s in refs)
            and len(set(refs)) == 4
            and self.rest_observation_reference not in (
                charge.physical_off_reference,charge.independent_review_reference)
            and self.independent_review_reference != charge.independent_review_reference
            and type(self.started_at_s) in (float,int)
            and type(self.completed_at_s) in (float,int)
            and isfinite(self.started_at_s) and isfinite(self.completed_at_s)
            and charge.completed_at_s <= self.started_at_s < self.completed_at_s
            and self.rest_method_qualified is True
            and self.comparable_starting_conditions_reviewed is True
            and self.physical_output_off_throughout_reviewed is True
        )


@dataclass(frozen=True)
class PostChargeRestMethod:
    """Immutable method inputs for the existing D063 REST qualifier."""
    method_reference: str
    minimum_rest_s: float
    maximum_battery_temp_span_c: float
    maximum_reported_rest_current_a: float

    def __post_init__(self):
        if (not isinstance(self.method_reference,str)
                or not self.method_reference.strip()
                or self.method_reference.strip()!=self.method_reference
                or any(type(x) not in (int,float) or not isfinite(x) or x<=0
                       for x in (self.minimum_rest_s,self.maximum_battery_temp_span_c))
                or type(self.maximum_reported_rest_current_a) not in (int,float)
                or not isfinite(self.maximum_reported_rest_current_a)
                or not 0<=self.maximum_reported_rest_current_a<=.03):
            raise ValueError("invalid reviewed postcharge REST method")


__all__ = ["ReviewedPostChargeRest","PostChargeRestMethod"]
