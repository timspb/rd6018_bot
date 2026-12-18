"""Pure measured CC accounting; actual samples only, never setpoint-filled gaps."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite


@dataclass(frozen=True)
class CCSample:
    monotonic_s: float
    voltage_v: float
    current_a: float  # actual discharge-positive measurement
    epoch: int = 0
    fresh: bool = True
    load_confirmed: bool = True
    source_timestamp_utc: str | None = None
    battery_temperature_c: float | None = None
    load_temperature_c: float | None = None


def valid_sample(s: CCSample) -> bool:
    return (
        isinstance(s, CCSample)
        and all(type(v) in (float, int) and isfinite(v)
                for v in (s.monotonic_s, s.voltage_v, s.current_a))
        and s.monotonic_s >= 0 and s.voltage_v > 0 and s.current_a >= 0
        and type(s.epoch) is int and s.epoch >= 0
        and s.fresh is True and s.load_confirmed is True
    )


@dataclass
class CCMeasurements:
    samples: list[CCSample] = field(default_factory=list)
    raw_samples: list[CCSample] = field(default_factory=list)
    ah: float = 0.0
    wh: float = 0.0
    gaps: int = 0

    def append(self, sample: CCSample, *, max_gap_s: float) -> bool:
        if isinstance(sample, CCSample):
            self.raw_samples.append(sample)
        if not valid_sample(sample):
            self.gaps += 1
            return False
        previous = self.samples[-1] if self.samples else None
        adjacent = previous is None or (
            valid_sample(previous)
            and previous.epoch == sample.epoch
            and 0 < sample.monotonic_s - previous.monotonic_s <= max_gap_s
        )
        if previous is not None and not adjacent:
            self.gaps += 1
        if previous is not None and adjacent:
            dt = sample.monotonic_s - previous.monotonic_s
            self.ah += (previous.current_a + sample.current_a) * dt / 7200
            self.wh += (
                previous.voltage_v * previous.current_a
                + sample.voltage_v * sample.current_a
            ) * dt / 7200
        self.samples.append(sample)
        return adjacent
