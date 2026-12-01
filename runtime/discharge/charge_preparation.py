"""Independent scientific full-charge qualification before D18 CAPACITY.

This reviews a completed *model-specific* charge and independently witnessed
physical OFF. It is not a D08 Output command, an SOC estimator, a REST review
or a substitute for subsequent full-protocol discharge metrology.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ReviewedFullChargePreparation:
    battery_id: str
    model_profile_reference: str
    charge_session_reference: str
    physical_off_reference: str
    independent_review_reference: str
    completed_at_s: float
    model_profile_applicability_reviewed: bool
    model_charge_endpoint_reviewed: bool
    physical_off_independently_reviewed: bool

    def valid_for(self, battery_id: str) -> bool:
        refs=(self.battery_id,self.model_profile_reference,
              self.charge_session_reference,self.physical_off_reference,
              self.independent_review_reference)
        return (self.battery_id == battery_id
                and all(isinstance(s,str) and s.strip()==s and s for s in refs)
                and len(set(refs[1:])) == 4
                and self.physical_off_reference.startswith("execution-port-off:")
                and type(self.completed_at_s) in (float,int)
                and isfinite(self.completed_at_s)
                and self.completed_at_s > 0
                and self.model_profile_applicability_reviewed is True
                and self.model_charge_endpoint_reviewed is True
                and self.physical_off_independently_reviewed is True)


__all__ = ["ReviewedFullChargePreparation"]
