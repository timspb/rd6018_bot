"""Native-measured CV endpoint and bounded exposure for existing FINISH owner.

No hardware calls, extra polling loop, chemical generalization or new stage
authority. The same recipe runner supplies its durable step clock, and the
existing Native reader supplies the physical measurements. Missing independent
containment or through-OFF bounds block positive completion.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from rd6018_telemetry import DEFAULT_CRITICAL_MAX_SKEW_S
from runtime.telemetry.native_observation import qualify_native_fields
from runtime.charge.strategy.manufacturer_finish_program import (
    FinishObservation, FinishProgram,
)

# Observation-continuity limit, not a duration credited toward endpoint.
MAX_QUALIFIED_NATIVE_GAP_S = 90.0


@dataclass
class NativeFinishWindow:
    """Process-local contiguous Native CV tail; never restores old hold time."""

    last_observed_s: float | None = None
    tail_started_s: float | None = None

    def observe(
        self, *, program: FinishProgram, step_entered_s: float,
        energization_lower_bound_s: float | None, now_s: float,
        voltage_v: float, current_a: float, temp_c: float,
        native_cv: bool, through_off_upper_s: float | None,
        physical_guard_proven: bool,
        native_protections_qualified: bool = False,
    ) -> FinishObservation:
        if not isinstance(program, FinishProgram):
            raise ValueError("reviewed_model_finish_program_required")
        values=(step_entered_s,energization_lower_bound_s,
                now_s,voltage_v,current_a,temp_c)
        if (any(type(x) not in (int,float) or not isfinite(x) for x in values)
                or not 0 < energization_lower_bound_s <= step_entered_s <= now_s
                or voltage_v<=0 or current_a<0 or type(native_cv) is not bool):
            raise ValueError("native_finish_cohort_or_clock_invalid")
        if self.last_observed_s is not None and now_s<=self.last_observed_s:
            raise ValueError("replayed_native_finish_timestamp")
        contiguous=(self.last_observed_s is not None
                    and now_s-self.last_observed_s<=MAX_QUALIFIED_NATIVE_GAP_S)
        in_tail=(native_cv and program.endpoint_voltage_lower_v is not None
                 and voltage_v>=program.endpoint_voltage_lower_v
                 and current_a<=program.endpoint_current_upper_a)
        if not in_tail:
            self.tail_started_s=None
        elif not contiguous or self.tail_started_s is None:
            self.tail_started_s=now_s
        self.last_observed_s=now_s
        held=(max(0.,now_s-self.tail_started_s)
              if in_tail and self.tail_started_s is not None else 0.)

        verified_limit=(type(through_off_upper_s) in (float,int)
                        and isfinite(through_off_upper_s)
                        and through_off_upper_s>0
                        and physical_guard_proven is True)
        # Runner step starts only after the hardware SET/ON; account from the
        # independently bounded earlier energization epoch, not just the ACK.
        wall=float(now_s-energization_lower_bound_s)
        return FinishObservation(
            wall_upper_s=wall,possible_on_upper_s=wall,
            through_off_upper_s=(float(through_off_upper_s)
                                 if verified_limit else None),
            voltage_v=float(voltage_v),current_a=float(current_a),
            battery_temp_c=float(temp_c),
            reviewed_endpoint_hold_s=held,
            native_fresh=True,session_stage_qualified=True,
            output_on_proven=True,
            physical_upper_bounds_qualified=bool(
                verified_limit and native_protections_qualified is True),
            physical_containment_qualified=bool(verified_limit),
            current_setpoint_readback_qualified=True,
            free_cv_qualified=native_cv,
        )


def qualify_native_finish_protections(
    live, *, program: FinishProgram, now_monotonic: float,
    expected_generation: int, expected_stamp: float,
) -> bool:
    """Require fresh coherent actual OVP/OCP/protection readbacks."""
    # R16 is an actual independent protection source; OVP/OCP readback
    # setpoints are NOT a software charge-admission policy (owner canon).
    # Physical U/I/T, exact model bounds, and edge watchdog are independently
    # checked by the existing FinishObservation/ExecutionPort owners.
    raw,qualified=qualify_native_fields(
        live,fields={"protection_code":"protection_code"},
        now_monotonic=now_monotonic)
    if not qualified or type(expected_generation) is not int:
        return False
    if type(expected_stamp) not in (int,float) or not isfinite(expected_stamp):
        return False
    item=raw["protection_code"]
    if (item["generation"]!=expected_generation
            or abs(item["stamp"]-expected_stamp)>
               DEFAULT_CRITICAL_MAX_SKEW_S):
        return False
    # R16=1/2 are observational OVP/OCP status, not software trips.
    # R16=3 (OPP) and unknown nonzero codes remain independently unsafe.
    return item["value"] in (0,1,2)


__all__=["NativeFinishWindow", "MAX_QUALIFIED_NATIVE_GAP_S",
         "qualify_native_finish_protections"]
