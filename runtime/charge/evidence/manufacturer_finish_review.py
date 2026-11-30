"""Exact-model documented FINISH requirement; no generic numeric algorithm.

A review records whether the manufacturer's documented service procedure
requires a separate finish after a completed MAIN electrical endpoint. It
does not create that procedure, admit a setpoint, or establish SOC/function.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pb_domain import BatteryChemistry


class FinishRequirement(str, Enum):
    MAIN_ONLY = "MAIN_ONLY"
    SEPARATE_FINISH_REQUIRED = "SEPARATE_FINISH_REQUIRED"


@dataclass(frozen=True)
class ManufacturerFinishReview:
    manufacturer: str
    model: str
    chemistry: BatteryChemistry
    evidence_reference: str
    requirement: FinishRequirement
    # The manufacturer method edition must be identified distinctly from
    # the charge program or battery's chemical family.
    method_revision: str

    def __post_init__(self):
        if (any(not isinstance(x,str) or not x.strip()
                or x != x.strip() for x in (
                    self.manufacturer,self.model,self.evidence_reference,
                    self.method_revision))
                or not isinstance(self.chemistry,BatteryChemistry)
                or not isinstance(self.requirement,FinishRequirement)):
            raise ValueError("model_specific_manufacturer_finish_review_invalid")

    def for_battery(self, identity) -> bool:
        return (getattr(identity,"manufacturer",None)==self.manufacturer
                and getattr(identity,"model",None)==self.model
                and getattr(identity,"chemistry",None) is self.chemistry)


def manufacturer_finish_from_document(raw) -> ManufacturerFinishReview:
    if not isinstance(raw,dict) or set(raw)!={
            "manufacturer","model","chemistry","evidence_reference",
            "requirement","method_revision"}:
        raise ValueError("manufacturer_finish_document_invalid")
    return ManufacturerFinishReview(
        manufacturer=raw["manufacturer"],model=raw["model"],
        chemistry=BatteryChemistry(raw["chemistry"]),
        evidence_reference=raw["evidence_reference"],
        requirement=FinishRequirement(raw["requirement"]),
        method_revision=raw["method_revision"])


def finish_status(review: ManufacturerFinishReview | None, identity, *,
                  electrical_profile_complete: bool) -> dict:
    if review is None or not review.for_battery(identity):
        return {
            "status":"MODEL_METHOD_UNESTABLISHED",
            "reason":"exact_battery_model_finish_review_missing_or_stale",
            "electrical_profile_complete":electrical_profile_complete,
            "manufacturer_finish_complete":False,
            "may_actuate":False,
        }
    requirement=review.requirement
    if not electrical_profile_complete:
        status="MAIN_ENDPOINT_NOT_COMPLETE"
        complete=False
    elif requirement is FinishRequirement.MAIN_ONLY:
        status="REVIEWED_MAIN_ONLY_COMPLETE"
        complete=True
    else:
        status="SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE"
        complete=False
    return {
        "status":status,
        "reason":"exact_manufacturer_model_method_review",
        "model":review.model,
        "method_revision":review.method_revision,
        "evidence_reference":review.evidence_reference,
        "requirement":requirement.value,
        "electrical_profile_complete":electrical_profile_complete,
        "manufacturer_finish_complete":complete,
        "may_actuate":False,
    }


__all__=["FinishRequirement","ManufacturerFinishReview",
         "manufacturer_finish_from_document","finish_status"]
