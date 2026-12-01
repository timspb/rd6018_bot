"""D13/D18 source-only discharge monitor using the canonical pure STOP policy.

This is an immutable reducer of externally supplied, independently qualified
samples; it has NO input polling, hardware driver, task, timer, database,
output command, STOP receipt or admission authority. Any STOP means
REQUEST OFF, not actual physical OFF. Missing or ambiguous evidence -> STOP.
No generic C20 cutoff/current/temperature/latency values are invented.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from runtime.discharge.stop_policy import (
    Exposure, Facts, Decision, Reason, Result, decide, finalize,
)
from runtime.discharge.program import ReviewedProgram, DischargeProgram, DischargeRegulation
from runtime.discharge.samples import (
    QualifiedLoadSample, finite_number, sample_proven, integrate_qualified_interval,
)



@dataclass(frozen=True)
class DischargeAttempt:
    session_id: str
    program: ReviewedProgram
    start_monotonic_s: float
    last_sample: QualifiedLoadSample | None = None
    observed_ah: float = 0.0
    observed_wh: float = 0.0
    sample_count: int = 0
    stop: Decision | None = None
    qualified_coverage: bool = True
    prepared_start_at_s: float | None = None
    preparation_charge_session_reference: str | None = None
    preparation_rest_observation_reference: str | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.session_id, str) or not self.session_id.strip()
                or not isinstance(self.program, ReviewedProgram)
                or not finite_number(self.start_monotonic_s)
                or self.start_monotonic_s < 0):
            raise ValueError("discharge_attempt_identity_invalid")

    @property
    def stopped(self) -> bool:
        return self.stop is not None


@dataclass(frozen=True)
class DischargeTick:
    attempt: DischargeAttempt
    decision: Decision
    exposure: Exposure
    observed_delta_ah: float
    observed_delta_wh: float

    def metadata(self) -> dict:
        return {
            "session_id": self.attempt.session_id,
            "battery_id": self.attempt.program.battery_id,
            "reason": self.decision.reason.value,
            "result": self.decision.result.value,
            "request_off": self.decision.request_off,
            "off_proven": False,
            "actuator_authority": False,
            "observed_ah": self.exposure.observed_ah,
            "observed_wh": self.exposure.observed_wh,
            "possibly_on_s": self.exposure.possibly_on_s,
            "qualified_coverage": self.attempt.qualified_coverage,
        }


def _time_exposure(attempt: DischargeAttempt, t: float,
                   *, valid: bool) -> Exposure:
    wall_s = t - attempt.start_monotonic_s
    # Until independently verified physical OFF, conservative upper dose
    # includes the whole elapsed time, even an observation gap.
    return Exposure(wall_s, wall_s, attempt.observed_ah,
                    attempt.observed_wh, valid)



def observe_discharge(
    attempt: DischargeAttempt, sample: QualifiedLoadSample | None, *,
    cancel: bool = False, early_protect_qualified: bool = False,
    other_safety_trip: bool = False, protocol_valid: bool = True,
) -> DischargeTick:
    """One bounded monitor tick, driven by an existing future owner only.

    First measurement must coincide with the independently identified
    actual-load-start boundary; a late first sample has unobserved exposure
    and yields DATA_INVALID. Any gap, restarted epoch, replay, lost fresh
    native proof or unknown interlock stops, never interpolates current.
    """
    if attempt.stop is not None:
        old = attempt.last_sample
        wall_s = max(0.0, old.monotonic_s - attempt.start_monotonic_s) if old else 0.0
        return DischargeTick(attempt, attempt.stop, _time_exposure(
            attempt, attempt.start_monotonic_s + wall_s, valid=attempt.qualified_coverage), 0., 0.)

    if sample is None:
        # No fresh measurement is never an invitation to run; the caller
        # must still use its independent physical STOP owner on loss.
        decision = decide(attempt.program.limits,
                          _time_exposure(attempt, attempt.start_monotonic_s, valid=False),
                          Facts(required_valid=False))
        stopped = replace(attempt, stop=decision, qualified_coverage=False)
        return DischargeTick(stopped, decision,
                             _time_exposure(stopped, stopped.start_monotonic_s, valid=False),
                             0., 0.)

    t = sample.monotonic_s
    if not finite_number(t):
        t = attempt.start_monotonic_s
    wall_s = max(0., t - attempt.start_monotonic_s)
    previous = attempt.last_sample
    first = previous is None
    chronology_ok = (
        sample.numeric_valid()
        and t >= attempt.start_monotonic_s
        and (t == attempt.start_monotonic_s if first else
             t > previous.monotonic_s
             and t - previous.monotonic_s <= attempt.program.max_sample_gap_s
             and sample.epoch == previous.epoch
             and sample.source_reference == previous.source_reference
             and sample.sequence > previous.sequence)
    )
    reviewed_flags_valid = all(type(x) is bool for x in (
        cancel, early_protect_qualified, other_safety_trip, protocol_valid,
    ))
    qualified = (sample_proven(sample) and chronology_ok
                 and reviewed_flags_valid
                 and (first or sample_proven(previous)))
    unsafe = (
        other_safety_trip is True
        or sample.rd_off_proven is False
        or sample.charge_path_isolated_proven is False
        or sample.no_backfeed_proven is False
        or sample.interlock_proven is False
        or sample.contact_safe is False
        or (sample.numeric_valid() and (
            sample.voltage_v > attempt.program.upper_v
            or sample.current_a > attempt.program.limits.i_upper
            or sample.voltage_v * sample.current_a > attempt.program.limits.p_upper
            or sample.battery_temperature_c > attempt.program.battery_temperature_upper_c
            or sample.load_temperature_c > attempt.program.load_temperature_upper_c))
    )
    observed_q = attempt.observed_ah
    observed_wh = attempt.observed_wh
    delta_q = delta_wh = 0.
    # Every independently measured CC endpoint must agree with the exact
    # reviewed method after allowing its *own* current/measurement error.
    # This applies to the first physical-load sample and every subsequent
    # observation, including the endpoint; no readback bit can replace it.
    # Dynamic excursions outside the validated band invalidate coverage and
    # request OFF instead of retrospectively averaging them away.
    cc_mismatch = (
        attempt.program.regulation is DischargeRegulation.CC
        and (attempt.program.cc_current_tolerance_a is None
             or abs(sample.current_a - attempt.program.target_setpoint)
                > attempt.program.cc_current_tolerance_a)
    )
    protocol_mismatch = (
        cc_mismatch
        or sample.regulation is not attempt.program.regulation
        or sample.setting_clipped is True
        or sample.sustained_current_mismatch is True
        or protocol_valid is not True
    )
    valid_interval = qualified and not unsafe and not protocol_mismatch
    if valid_interval and not first:
        delta_q, delta_wh = integrate_qualified_interval(previous, sample)
        observed_q += delta_q
        observed_wh += delta_wh
    coverage = attempt.qualified_coverage and valid_interval
    exposure = Exposure(wall_s, wall_s, observed_q, observed_wh,
                        attempt.qualified_coverage and qualified)
    profile = attempt.program
    dose_complete = (
        (profile.target_observed_ah is not None and observed_q >= profile.target_observed_ah)
        or (profile.target_active_s is not None and wall_s >= profile.target_active_s)
    )
    facts = Facts(
        mode=profile.mode.value,
        unsafe=unsafe,
        required_valid=qualified,
        early_protect=early_protect_qualified is True,
        endpoint=(qualified and sample.voltage_v <= profile.cutoff_v),
        dose_complete=dose_complete,
        protocol_valid=not protocol_mismatch,
        cancel=cancel is True,
    )
    decision = decide(profile.limits, exposure, facts)
    next_attempt = replace(
        attempt, last_sample=sample if valid_interval else attempt.last_sample,
        observed_ah=observed_q, observed_wh=observed_wh,
        sample_count=attempt.sample_count + (1 if valid_interval else 0),
        qualified_coverage=coverage,
        stop=decision if decision.request_off else None,
    )
    return DischargeTick(next_attempt, decision, exposure, delta_q, delta_wh)


def finalize_observed_discharge(
    tick: DischargeTick, *,
    independent_physical_load_off: bool | None,
    total_exposure_until_physical_off_bounded: bool | None,
    full_protocol_coverage_verified: bool | None,
) -> Result:
    """A decision to stop is NOT a successful completed capacity test."""
    return finalize(
        tick.decision,
        off_proven=independent_physical_load_off,
        coverage_valid=full_protocol_coverage_verified is True
        and tick.attempt.qualified_coverage,
        post_stop_bounds_proven=total_exposure_until_physical_off_bounded,
    )
