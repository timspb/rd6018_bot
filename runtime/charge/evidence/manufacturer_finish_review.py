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
    # Optional bounded numeric procedure. Never enough to admit execution.
    program: object | None = None

    def __post_init__(self):
        if (any(not isinstance(x,str) or not x.strip()
                or x != x.strip() for x in (
                    self.manufacturer,self.model,self.evidence_reference,
                    self.method_revision))
                or not isinstance(self.chemistry,BatteryChemistry)
                or not isinstance(self.requirement,FinishRequirement)):
            raise ValueError("model_specific_manufacturer_finish_review_invalid")

        if self.program is not None:
            from runtime.charge.strategy.manufacturer_finish_program import FinishProgram
            if (not isinstance(self.program,FinishProgram)
                    or self.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
                    or self.program.source_reference != self.evidence_reference):
                raise ValueError("exact_model_finish_program_requires_same_manufacturer_source")

    def for_battery(self, identity) -> bool:
        return (getattr(identity,"manufacturer",None)==self.manufacturer
                and getattr(identity,"model",None)==self.model
                and getattr(identity,"chemistry",None) is self.chemistry)


def manufacturer_finish_from_document(raw) -> ManufacturerFinishReview:
    known={"manufacturer","model","chemistry","evidence_reference",
           "requirement","method_revision"}
    if not isinstance(raw,dict) or set(raw) not in (known,known|{"program"}):
        raise ValueError("manufacturer_finish_document_invalid")
    return ManufacturerFinishReview(
        manufacturer=raw["manufacturer"],model=raw["model"],
        chemistry=BatteryChemistry(raw["chemistry"]),
        evidence_reference=raw["evidence_reference"],
        requirement=FinishRequirement(raw["requirement"]),
        method_revision=raw["method_revision"],
        program=(__import__("runtime.charge.strategy.manufacturer_finish_program",
                            fromlist=["finish_program_from_document"])
                 .finish_program_from_document(raw["program"])
                 if raw.get("program") is not None else None))


def finish_status(review: ManufacturerFinishReview | None, identity, *,
                  electrical_profile_complete: bool) -> dict:
    if review is None or not review.for_battery(identity):
        return {
            "status":"MODEL_METHOD_UNESTABLISHED",
            "reason":"exact_battery_model_finish_review_missing_or_stale",
            "electrical_profile_complete":electrical_profile_complete,
            "manufacturer_finish_complete":False,
            "physical_off_proven":False,
            "may_actuate":False,
        }
    requirement=review.requirement
    if not electrical_profile_complete:
        status="MAIN_ENDPOINT_NOT_COMPLETE"
        complete=False
    elif requirement is FinishRequirement.MAIN_ONLY:
        # MAIN endpoint means the existing owner REQUESTED OFF, not that
        # the physical load is already confirmed OFF. Never call it done.
        status="REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING"
        complete=False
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
        "reviewed_numeric_program_present":review.program is not None,
        "reviewed_numeric_endpoint_defined":(
            review.program is not None
            and review.program.endpoint_voltage_lower_v is not None),
        "electrical_profile_complete":electrical_profile_complete,
        "manufacturer_finish_complete":complete,
        "physical_off_proven":False,
        "may_actuate":False,
    }


__all__=["FinishRequirement","ManufacturerFinishReview",
         "manufacturer_finish_from_document","finish_status"]
