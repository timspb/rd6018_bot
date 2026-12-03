"""Charge Ah accumulation from normalized snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import uuid

from .snapshot import TelemetrySnapshot


@dataclass(frozen=True)
class AccumulatorState:
    accumulated_ah: float = 0.0
    session_started_at: Optional[float] = None
    last_timestamp: Optional[float] = None
    last_current: Optional[float] = None


class ChargeAccumulator:
    def __init__(self, state: AccumulatorState | None = None) -> None:
        self.state = state or AccumulatorState()

    def start(self, timestamp: float) -> None:
        self.state = AccumulatorState(self.state.accumulated_ah, timestamp, timestamp, None)

    def add(self, snapshot: TelemetrySnapshot) -> float:
        timestamp, current = snapshot.timestamp, snapshot.current
        if timestamp is None or current is None:
            return self.state.accumulated_ah
        if self.state.session_started_at is None:
            self.state = AccumulatorState(self.state.accumulated_ah, timestamp, timestamp, float(current))
            return self.state.accumulated_ah
        if self.state.last_timestamp is None or timestamp < self.state.last_timestamp:
            raise ValueError("telemetry timestamps must be monotonic")
        # A positive charging current is integrated with a trapezoid rule.
        # The previous current is deliberately not inferred from history here;
        # callers provide snapshots and this accumulator remains state-only.
        previous_current = self.state.last_current if self.state.last_current is not None else float(current)
        delta_ah = max(0.0, (previous_current + float(current)) / 2.0) * (timestamp - self.state.last_timestamp) / 3600.0
        self.state = AccumulatorState(
            self.state.accumulated_ah + delta_ah,
            self.state.session_started_at,
            timestamp,
            float(current),
        )
        return self.state.accumulated_ah

    def reset(self) -> None:
        self.state = AccumulatorState()

    def restore(self, state: AccumulatorState) -> None:
        if state.accumulated_ah < 0:
            raise ValueError("restored Ah must not be negative")
        self.state = state


# Process-local observation identity, not a permission or signature.
EXPOSURE_SCHEMA_VERSION = 2
_EXPOSURE_PROCESS_EPOCH = uuid.uuid4().hex
_EXPOSURE_SOURCES = {
    "battery_voltage": "battery_voltage", "current": "current",
    "power": "power", "output_state_code_v2": "output_state_code_v2",
    "voltage": "voltage", "temp_ext": "temp_ext",
    "regulation_code": "regulation_code", "protection_code": "protection_code",
    "set_voltage_readback_v2": "configured_voltage",
    "set_current_readback_v2": "configured_current",
}


# Evidence projection for recovery exposures, using existing Native callbacks.
# Unlike the compatibility Ah accumulator, missing data never becomes zero.
def recovery_exposure_sample(live, *, segment, now_monotonic, interrupted=False):
    from rd6018_telemetry import finite_float, as_bool
    from runtime.telemetry.native_observation import qualify_native_fields
    raw, native_fresh = qualify_native_fields(
        live, fields=_EXPOSURE_SOURCES, now_monotonic=now_monotonic)
    valid = (native_fresh
             and raw["output_state_code_v2"]["value"] in (0.,1.)
             and as_bool(live.get("switch")) is bool(raw["output_state_code_v2"]["value"])
             and raw["regulation_code"]["value"] in (0.,1.)
             and all(raw[k]["value"] >= 0 for k in ("battery_voltage","voltage","current","power"))
             and all(raw[k]["value"] > 0 for k in ("set_voltage_readback_v2","set_current_readback_v2")))
    return_data = {"schema_version": EXPOSURE_SCHEMA_VERSION,
                   "process_epoch": _EXPOSURE_PROCESS_EPOCH,
                   "consumed_monotonic": now_monotonic}
    return {**return_data, "segment":list(segment), "valid":bool(valid),
            "native_fresh":bool(native_fresh), "interrupted":bool(interrupted),
            "fields":raw, "native_ah":finite_float(live.get("ah")),
            "native_wh":finite_float(live.get("wh"))}


def summarize_recovery_exposure(samples, *, max_gap_s):
    """Report D08 observed intervals using the same incremental source owner.

    A batch call and a D34 streaming call have identical interval, provenance,
    cadence and replay semantics; neither authorizes a hardware action.
    """
    from runtime.telemetry.recovery_exposure_stream import RecoveryExposureStream
    stream=RecoveryExposureStream(max_gap_s=max_gap_s)
    for sample in samples:
        stream.observe(sample)
    return stream.summary()
