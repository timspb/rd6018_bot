"""D13 independent electronic-load observation and qualified Ah/Wh segment.

This is a read-only *data contract*, not an actual BW600 decoder or a
physical readback validator. All quality flags must originate upstream from
independent, accepted sources. A WiFi packet or command ACK alone cannot
set any of the physical-proven flags to True.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from runtime.discharge.program import DischargeRegulation


def finite_number(value: float) -> bool:
    return type(value) in (int, float) and isfinite(value)


@dataclass(frozen=True)
class QualifiedLoadSample:
    monotonic_s: float
    voltage_v: float
    current_a: float
    battery_temperature_c: float
    load_temperature_c: float
    epoch: str
    sequence: int
    source_reference: str
    regulation: DischargeRegulation
    fresh_proven: bool
    measurement_qualified: bool
    load_on_proven: bool
    rd_off_proven: bool
    charge_path_isolated_proven: bool
    no_backfeed_proven: bool
    battery_kelvin_proven: bool
    local_cutoff_readback_ok: bool
    local_cutoff_enforced_proven: bool
    setpoint_readback_ok: bool
    interlock_proven: bool
    contact_safe: bool
    # These are already-reviewed downstream diagnostic facts, not a new
    # sample-window or threshold owner.
    sustained_current_mismatch: bool = False
    setting_clipped: bool = False

    def numeric_valid(self) -> bool:
        return (
            all(finite_number(x) for x in (
                self.monotonic_s, self.voltage_v, self.current_a,
                self.battery_temperature_c, self.load_temperature_c))
            and self.monotonic_s >= 0
            and self.voltage_v > 0
            and self.current_a > 0
            and isinstance(self.epoch, str) and bool(self.epoch.strip())
            and type(self.sequence) is int and self.sequence >= 0
            and isinstance(self.source_reference, str) and bool(self.source_reference.strip())
            and isinstance(self.regulation, DischargeRegulation)
        )


def sample_proven(sample: QualifiedLoadSample) -> bool:
    return (
        sample.numeric_valid()
        and sample.fresh_proven is True
        and sample.measurement_qualified is True
        and sample.load_on_proven is True
        and sample.battery_kelvin_proven is True
        and sample.local_cutoff_readback_ok is True
        and sample.local_cutoff_enforced_proven is True
        and sample.setpoint_readback_ok is True
        and sample.interlock_proven is True
        and sample.rd_off_proven is True
        and sample.charge_path_isolated_proven is True
        and sample.no_backfeed_proven is True
        and sample.contact_safe is True
    )


def integrate_qualified_interval(
    old: QualifiedLoadSample, new: QualifiedLoadSample,
) -> tuple[float, float]:
    """Integrate *one pre-qualified contiguous same-mode* interval.

    The monitor alone owns whether the segment is qualified. This routine
    must never bridge ON/OFF, an epoch restart, a gap, a regulation change or
    an abnormal unsafe sample. Exact V*I integral for linear endpoints.
    """
    dt = new.monotonic_s - old.monotonic_s
    if not finite_number(dt) or dt <= 0:
        raise ValueError("positive_verified_sample_interval_required")
    q_ah = (old.current_a + new.current_a) * dt / 7200
    w_wh = dt * (
        2 * old.voltage_v * old.current_a
        + old.voltage_v * new.current_a
        + new.voltage_v * old.current_a
        + 2 * new.voltage_v * new.current_a
    ) / 21600
    return q_ah, w_wh
