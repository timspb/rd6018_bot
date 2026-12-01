"""Finite exact-model FINISH policy, independent of RD6018 stage actuation.

Every numeric bound is from a separately reviewed manufacturer method. The
strategy never issues ON/SET, creates an executor, infers full SOC, or assumes
a proposed OFF has physically happened.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite


def positive(x) -> bool:
    return type(x) in (float,int) and isfinite(x) and x > 0


@dataclass(frozen=True)
class FinishProgram:
    source_reference: str
    voltage_setpoint_v: float
    current_setpoint_a: float
    voltage_upper_v: float
    current_upper_a: float
    battery_temp_upper_c: float
    max_wall_s: float
    max_possible_on_s: float
    max_charge_ah: float
    max_charge_wh: float
    # Reviewed electrical endpoint, NOT usable-function or electrolyte proof.
    endpoint_current_upper_a: float
    endpoint_hold_s: float
    # Mandatory for NEW review. Legacy persisted records deserialize with
    # None, but cannot establish a current-tail endpoint without new review.
    endpoint_voltage_lower_v: float | None = None

    def __post_init__(self):
        if not isinstance(self.source_reference,str) or not self.source_reference.strip():
            raise ValueError("finish_manufacturer_numeric_source_required")
        values=(self.voltage_setpoint_v,self.current_setpoint_a,
                self.voltage_upper_v,self.current_upper_a,
                self.battery_temp_upper_c,self.max_wall_s,
                self.max_possible_on_s,self.max_charge_ah,self.max_charge_wh,
                self.endpoint_current_upper_a,self.endpoint_hold_s)
        if not all(positive(x) for x in values):
            raise ValueError("finish_numeric_positive_finite_review_required")
        if (self.voltage_setpoint_v>self.voltage_upper_v
                or self.current_setpoint_a>self.current_upper_a
                or self.endpoint_current_upper_a>self.current_setpoint_a
                or self.endpoint_hold_s>=self.max_possible_on_s
                or self.max_possible_on_s>self.max_wall_s
                or (self.endpoint_voltage_lower_v is not None and (
                    not positive(self.endpoint_voltage_lower_v)
                    or self.endpoint_voltage_lower_v>self.voltage_setpoint_v))):
            raise ValueError("finish_method_bounds_inconsistent")


def finish_program_from_document(raw) -> FinishProgram:
    required=set(FinishProgram.__dataclass_fields__)
    if not isinstance(raw,dict) or set(raw) not in (
            required,required-{"endpoint_voltage_lower_v"}):
        raise ValueError("invalid_finish_numeric_program_document")
    return FinishProgram(**raw)


class FinishDisposition(str,Enum):
    OBSERVE="OBSERVE"
    REQUEST_OFF_ENDPOINT="REQUEST_OFF_ENDPOINT"
    REQUEST_OFF_LIMIT="REQUEST_OFF_LIMIT"
    REQUEST_OFF_SAFETY="REQUEST_OFF_SAFETY"
    REQUEST_OFF_DATA="REQUEST_OFF_DATA"


@dataclass(frozen=True)
class FinishObservation:
    # Conservatively accounted potentially ON time since physical admission.
    wall_upper_s: float | None
    possible_on_upper_s: float | None
    # Bound to physically completed OFF; do not use ordinary polling interval.
    through_off_upper_s: float | None
    voltage_v: float | None
    current_a: float | None
    battery_temp_c: float | None
    reviewed_endpoint_hold_s: float | None
    native_fresh: bool
    session_stage_qualified: bool
    output_on_proven: bool
    physical_upper_bounds_qualified: bool
    # Independent owner has proved real ceilings of both U and I.
    physical_containment_qualified: bool
    # The current-limit ceiling must be proved not to clip the physical
    # charging current; otherwise a low tail is not a chemical endpoint.
    current_setpoint_readback_qualified: bool = False
    free_cv_qualified: bool = False


@dataclass(frozen=True)
class FinishDecision:
    disposition: FinishDisposition
    reason: str
    request_off: bool
    can_claim_completed: bool=False
    may_actuate: bool=False

    def metadata(self):
        return {
            "disposition":self.disposition.value,
            "reason":self.reason,
            "request_off":self.request_off,
            "physical_off_proven":False,
            "can_claim_completed":False,
            "may_actuate":False,
        }


def decide_finish(program: FinishProgram, observed: FinishObservation) -> FinishDecision:
    """Request-only policy; existing single executor owns actual terminal OFF.

    Safety always outranks the reviewed tail endpoint. Time/Ah/Wh are
    conservatively accounted using physical ceilings, not telemetry sums.
    """
    if not isinstance(program,FinishProgram) or not isinstance(observed,FinishObservation):
        return FinishDecision(FinishDisposition.REQUEST_OFF_DATA,"finish_typed_evidence_missing",True)
    fields=(observed.wall_upper_s,observed.possible_on_upper_s,
            observed.through_off_upper_s,observed.voltage_v,
            observed.current_a,observed.battery_temp_c,
            observed.reviewed_endpoint_hold_s)
    if (any(type(x) not in (int,float) or not isfinite(x) for x in fields)
            or any(x<0 for x in fields)
            or observed.native_fresh is not True
            or observed.session_stage_qualified is not True
            or observed.output_on_proven is not True
            or observed.physical_upper_bounds_qualified is not True
            or observed.physical_containment_qualified is not True
            or observed.current_setpoint_readback_qualified is not True
            or observed.possible_on_upper_s>observed.wall_upper_s
            or observed.reviewed_endpoint_hold_s>observed.possible_on_upper_s
            or observed.through_off_upper_s<=0):
        return FinishDecision(FinishDisposition.REQUEST_OFF_DATA,"finish_evidence_unqualified",True)
    if (observed.voltage_v>program.voltage_upper_v
            or observed.current_a>program.current_upper_a
            or observed.battery_temp_c>=program.battery_temp_upper_c):
        return FinishDecision(FinishDisposition.REQUEST_OFF_SAFETY,"finish_physical_envelope_exceeded",True)
    next_on=observed.possible_on_upper_s+observed.through_off_upper_s
    next_wall=observed.wall_upper_s+observed.through_off_upper_s
    # Conservative cumulative maximum dose under verified upper bounds.
    if (next_on>=program.max_possible_on_s
            or next_wall>=program.max_wall_s
            or next_on*program.current_upper_a/3600>=program.max_charge_ah
            or next_on*program.voltage_upper_v*program.current_upper_a/3600>=program.max_charge_wh):
        return FinishDecision(FinishDisposition.REQUEST_OFF_LIMIT,"finish_conservative_budget_limit",True)
    if program.endpoint_voltage_lower_v is None:
        return FinishDecision(FinishDisposition.REQUEST_OFF_DATA,
                              "finish_legacy_endpoint_voltage_review_missing",True)
    if (observed.free_cv_qualified is True
            and observed.voltage_v>=program.endpoint_voltage_lower_v
            and observed.current_a<=program.endpoint_current_upper_a
            and observed.reviewed_endpoint_hold_s>=program.endpoint_hold_s):
        return FinishDecision(FinishDisposition.REQUEST_OFF_ENDPOINT,
                              "finish_reviewed_electrical_endpoint_request_off",True)
    return FinishDecision(FinishDisposition.OBSERVE,"finish_reviewed_phase_continues",False)


__all__=["FinishProgram","FinishObservation","FinishDisposition",
         "FinishDecision","finish_program_from_document","decide_finish"]
