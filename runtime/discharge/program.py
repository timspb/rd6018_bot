"""D13.5 reviewed discharge profile and paper-envelope validation.

Pure engineering check ONLY. Transport granularity, real BW600-FX ratings,
accuracy, setting readback and local cutoff latency are separately unproven;
passing this type must never enable a load. No universal cutoff, Ah, C-rate,
load temperature, current, timeout or latency defaults are supplied.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from runtime.discharge.stop_policy import Limits


class DischargeProgram(str, Enum):
    CAPACITY = "CAPACITY"
    # Diagnostic Ah available from current (possibly UNKNOWN) SOC to the
    # reviewed cutoff. It is NOT the battery's prepared available capacity.
    RESIDUAL_CHARGE = "RESIDUAL_CHARGE"
    PARTIAL = "PARTIAL"
    LOAD_TEST = "LOAD_TEST"


class DischargeRegulation(str, Enum):
    CC = "CC"
    CP = "CP"
    CR = "CR"


def _positive(value: float) -> bool:
    return type(value) in (int, float) and isfinite(value) and value > 0


@dataclass(frozen=True)
class ReviewedProgram:
    battery_id: str
    program_reference: str
    method_reference: str
    mode: DischargeProgram
    regulation: DischargeRegulation
    target_setpoint: float
    cutoff_v: float
    upper_v: float
    max_sample_gap_s: float
    battery_temperature_upper_c: float
    load_temperature_upper_c: float
    limits: Limits
    target_observed_ah: float | None = None
    target_active_s: float | None = None
    # Method-specific measured CC deviation; never silently use a generic
    # accuracy number or assume that a setpoint readback proves load current.
    cc_current_tolerance_a: float | None = None
    # Maximum elapsed time from qualified REST to load start must come from
    # the exact scientific method, not an arbitrary global time window.
    max_preparation_age_s: float | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.battery_id, str) or not self.battery_id.strip()
                or not isinstance(self.program_reference, str)
                or not self.program_reference.strip()
                or not isinstance(self.method_reference, str)
                or not self.method_reference.strip()
                or not isinstance(self.mode, DischargeProgram)
                or not isinstance(self.regulation, DischargeRegulation)
                or not isinstance(self.limits, Limits)):
            raise ValueError("reviewed_program_identity_and_limits_required")
        values = (self.target_setpoint, self.cutoff_v, self.upper_v,
                  self.max_sample_gap_s, self.battery_temperature_upper_c,
                  self.load_temperature_upper_c)
        if not all(_positive(x) for x in values) or not self.cutoff_v < self.upper_v:
            raise ValueError("reviewed_program_physical_bounds_invalid")

        if self.mode in (DischargeProgram.CAPACITY,DischargeProgram.RESIDUAL_CHARGE) and self.regulation is not DischargeRegulation.CC:
            raise ValueError("capacity_requires_constant_current_no_CP_CR_CV")

        if self.max_preparation_age_s is not None and not _positive(
                self.max_preparation_age_s):
            raise ValueError("reviewed_preparation_age_invalid")
        if self.regulation is DischargeRegulation.CC:
            if (self.cc_current_tolerance_a is not None
                    and (not _positive(self.cc_current_tolerance_a)
                         or self.cc_current_tolerance_a >= self.target_setpoint)):
                raise ValueError("reviewed_cc_current_tolerance_invalid")
        elif self.cc_current_tolerance_a is not None:
            raise ValueError("cc_current_tolerance_not_applicable")
        # Paper envelope only. Actual settings and protective limits must be
        # measured and qualified on the exact FX hardware before actuation.
        if self.regulation is DischargeRegulation.CC:
            worst_i = self.target_setpoint + (self.cc_current_tolerance_a or 0.)
            worst_p = self.upper_v * worst_i
        elif self.regulation is DischargeRegulation.CP:
            worst_i = self.target_setpoint / self.cutoff_v
            worst_p = self.target_setpoint
        else:
            worst_i = self.upper_v / self.target_setpoint
            worst_p = self.upper_v * worst_i
        if worst_i > self.limits.i_upper or worst_p > self.limits.p_upper:
            raise ValueError("reviewed_program_exceeds_independent_I_P_bounds")

        for value in (self.target_observed_ah, self.target_active_s):
            if value is not None and not _positive(value):
                raise ValueError("reviewed_dose_target_invalid")
        if self.mode in (DischargeProgram.CAPACITY,DischargeProgram.RESIDUAL_CHARGE) and (
                self.target_observed_ah is not None or self.target_active_s is not None):
            raise ValueError("C20_capacity_is_fixed_CC_to_reviewed_cutoff")
        if self.mode not in (DischargeProgram.CAPACITY,DischargeProgram.RESIDUAL_CHARGE) and (
                self.target_observed_ah is None and self.target_active_s is None):
            raise ValueError("partial_or_load_test_needs_reviewed_dose_target")
