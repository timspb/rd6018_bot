"""Charge Ah accumulation from normalized snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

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


# Evidence projection for recovery exposures, using existing Native callbacks.
# Unlike the compatibility Ah accumulator, missing data never becomes zero.
def recovery_exposure_sample(live, *, segment, now_monotonic, interrupted=False):
    from collections.abc import Mapping
    from rd6018_telemetry import (
        finite_float, as_bool, DEFAULT_CRITICAL_MAX_AGE_S, DEFAULT_CRITICAL_MAX_SKEW_S,
    )
    fields = ("battery_voltage", "current", "power", "output_state_code_v2")
    meta = live.get("_meta")
    raw = {}
    stamps, generations, identities = [], set(), set()
    valid = True
    for key in fields:
        item = meta.get(key) if isinstance(meta, Mapping) else None
        item = item if isinstance(item, Mapping) else {}
        value = finite_float(live.get(key))
        stamp = finite_float(item.get("subscription_timestamp_monotonic"))
        generation = item.get("connection_generation")
        identity = (item.get("device_id"), item.get("key"))
        raw[key] = {"value":value, "stamp":stamp, "generation":generation,
                    "source":item.get("source"), "source_key":item.get("source_key"),
                    "status":item.get("status"), "native_type":item.get("native_type")}
        if (item.get("source") != "esp_native_api"
                or item.get("source_key") != key
                or item.get("native_type") != "SensorState"
                or item.get("status") != "ok"
                or type(generation) is not int
                or any(type(x) is not int for x in identity)
                or identity in identities
                or value is None or stamp is None
                or not 0 <= now_monotonic-stamp <= DEFAULT_CRITICAL_MAX_AGE_S):
            valid = False
            continue
        stamps.append(stamp)
        generations.add(generation)
        identities.add(identity)
    valid = (valid and len(stamps)==len(fields) and len(generations)==1
             and max(stamps)-min(stamps)<=DEFAULT_CRITICAL_MAX_SKEW_S
             and raw["output_state_code_v2"]["value"] in (0.,1.)
             and as_bool(live.get("switch")) is bool(raw["output_state_code_v2"]["value"])
             and all(raw[k]["value"] >= 0 for k in fields[:-1]))
    return {"segment":list(segment), "valid":bool(valid), "interrupted":bool(interrupted),
            "fields":raw, "native_ah":finite_float(live.get("ah")),
            "native_wh":finite_float(live.get("wh"))}


def summarize_recovery_exposure(samples, *, max_gap_s):
    """Observed intervals only; never a budget authorization or full-session total.

    Integrate actual current and reported output power, not setpoints. OFF
    endpoints, reconnects, missing/duplicated callbacks and transitions
    break coverage. Endpoint sampling cannot prove continuous physical ON.
    """
    import math
    if not math.isfinite(max_gap_s) or max_gap_s <= 0:
        raise ValueError("positive observation gap required")
    active_s = ah = wh = 0.
    accepted = rejected = off_intervals = 0
    previous = None
    for sample in samples:
        before, previous = previous, sample
        if before is None and sample is None:
            continue
        if (not before or not sample or not before.get("valid") or not sample.get("valid")
                or sample.get("interrupted") or before["segment"] != sample["segment"]):
            rejected += 1
            continue
        a,b=before["fields"],sample["fields"]
        deltas=[b[k]["stamp"]-a[k]["stamp"] for k in a]
        if (any(a[k]["generation"] != b[k]["generation"] for k in a)
                or any(not 0 < dt <= max_gap_s for dt in deltas)):
            rejected += 1
            continue
        if a["output_state_code_v2"]["value"] == b["output_state_code_v2"]["value"] == 0:
            off_intervals += 1
            continue
        if a["output_state_code_v2"]["value"] != 1 or b["output_state_code_v2"]["value"] != 1:
            rejected += 1
            continue
        dt=b["current"]["stamp"]-a["current"]["stamp"]
        dp=b["power"]["stamp"]-a["power"]["stamp"]
        active_s += dt
        ah += (a["current"]["value"]+b["current"]["value"])*dt/7200.
        wh += (a["power"]["value"]+b["power"]["value"])*dp/7200.
        accepted += 1
    return {"observed_on_interval_s":active_s, "estimated_ah":ah, "estimated_wh":wh,
            "accepted_intervals":accepted, "rejected_intervals":rejected,
            "observed_off_intervals":off_intervals,
            "coverage":"observed_intervals_only", "budget_eligible":False}
