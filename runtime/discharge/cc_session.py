"""Offline-only CC session coordinator; no actuator or second hardware owner."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

from runtime.discharge.cc_measurements import CCMeasurements, CCSample, valid_sample
from runtime.discharge.cc_profiles import ProfileKind, ResolvedCC
from runtime.discharge.stop_policy import (
    Decision, Exposure, Facts, Limits, Result, decide, finalize,
)


@dataclass
class CCSession:
    profile: ResolvedCC
    limits: Limits
    measurements: CCMeasurements = field(default_factory=CCMeasurements)
    decision: Decision | None = None

    def observe(self, sample: CCSample, *, max_gap_s: float, wall_s: float,
                unsafe: bool = False, cancel: bool = False,
                protocol_valid: bool = True) -> Decision:
        """Offline tick: STOP output is a request, never physical OFF proof."""
        if self.decision is not None:
            return self.decision
        sane_clock = (
            type(wall_s) in (float, int) and isfinite(wall_s) and wall_s >= 0
            and type(max_gap_s) in (float, int) and isfinite(max_gap_s)
            and max_gap_s > 0
        )
        valid = valid_sample(sample) and sane_clock
        # Archive raw input even when freshness/clock validation fails.
        adjacent = self.measurements.append(
            sample, max_gap_s=max_gap_s if sane_clock else 0.0,
        )
        good = valid and adjacent and (
            sample.current_a <= self.limits.i_upper
            and sample.voltage_v * sample.current_a <= self.limits.p_upper
        )
        elapsed = float(wall_s) if sane_clock else 0.
        exposure = Exposure(
            wall_s=elapsed, possibly_on_s=elapsed,
            observed_ah=self.measurements.ah,
            observed_wh=self.measurements.wh, qualified=good,
        )
        facts = Facts(
            mode=("CAPACITY" if self.profile.kind is ProfileKind.STANDARD
                  else "PARTIAL"),
            unsafe=unsafe or (valid and not good and adjacent),
            required_valid=good,
            endpoint=bool(valid and sample.voltage_v <= self.profile.cutoff_v),
            protocol_valid=protocol_valid, cancel=cancel,
        )
        result = decide(self.limits, exposure, facts)
        if result.request_off:
            self.decision = result
        return result

    def final_result(self, *, off_proven: bool, coverage_valid: bool,
                     post_stop_bounds_proven: bool) -> Result:
        if self.decision is None:
            return Result.PENDING
        return finalize(self.decision, off_proven=off_proven,
                        coverage_valid=coverage_valid,
                        post_stop_bounds_proven=post_stop_bounds_proven)

    def report(self) -> dict:
        return {
            "battery_id": self.profile.battery_id,
            "scope": self.profile.scope.value, "kind": self.profile.kind.value,
            "current_target_a": self.profile.current_a,
            "cutoff_v": self.profile.cutoff_v,
            "ah": self.measurements.ah, "wh": self.measurements.wh,
            "samples": len(self.measurements.samples),
            "gaps": self.measurements.gaps,
            "stop_reason": self.decision.reason.value if self.decision else None,
            "physical_off_proven": False,
            "start_authorized": False,
        }
