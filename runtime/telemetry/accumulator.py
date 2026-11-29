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
    from collections.abc import Mapping
    from rd6018_telemetry import (
        finite_float, as_bool, DEFAULT_CRITICAL_MAX_AGE_S, DEFAULT_CRITICAL_MAX_SKEW_S,
    )
    fields = _EXPOSURE_SOURCES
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
                    "status":item.get("status"), "native_type":item.get("native_type"),
                    "device_id":identity[0], "key":identity[1],
                    "last_reported":item.get("last_reported")}
        if (item.get("source") != "esp_native_api"
                or item.get("source_key") != fields[key]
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
    native_fresh = (valid and len(stamps)==len(fields) and len(generations)==1
                    and max(stamps)-min(stamps)<=DEFAULT_CRITICAL_MAX_SKEW_S)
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
    """Observed intervals only; never a budget authorization or full-session total.

    Integrate actual current and reported output power, not setpoints. OFF
    endpoints, reconnects, missing/duplicated callbacks and transitions
    break coverage. Endpoint sampling cannot prove continuous physical ON.
    """
    import math
    if not math.isfinite(max_gap_s) or max_gap_s <= 0:
        raise ValueError("positive observation gap required")
    from collections.abc import Mapping
    from rd6018_telemetry import finite_float
    active_s = ah = wh = 0.
    accepted = rejected = off_intervals = legacy_samples = 0
    consumed_intervals = []
    callback_intervals = []
    previous = None
    # Within each process and Native connection, reject old or repeated
    # timestamps even after a broken interval. Across process epochs we
    # may sum independently observed pieces, never their connecting edge.
    high_water = {}
    for sample in samples:
        before, previous = previous, None
        if not isinstance(sample, Mapping):
            if before is not None:
                rejected += 1
            continue
        if sample.get("schema_version") != EXPOSURE_SCHEMA_VERSION:
            legacy_samples += 1
            rejected += 1
            continue
        fields = sample.get("fields")
        epoch = sample.get("process_epoch")
        consumed = finite_float(sample.get("consumed_monotonic"))
        if (sample.get("valid") is not True or not isinstance(fields, Mapping)
                or set(fields) != set(_EXPOSURE_SOURCES)
                or not isinstance(epoch,str) or not epoch or consumed is None
                or type(sample.get("consumed_monotonic")) not in (float,int)
                or not isinstance(sample.get("segment"),list)):
            rejected += 1
            continue
        # Stored evidence is untrusted input: validate the numeric fields
        # needed by the integration; malformed rows are gaps, not exceptions.
        if any(not isinstance(f,Mapping) or finite_float(f.get("stamp")) is None
               or finite_float(f.get("value")) is None
               or type(f.get("generation")) is not int
               or type(f.get("device_id")) is not int or type(f.get("key")) is not int
               for f in fields.values()):
            rejected += 1
            continue
        if (len({f["generation"] for f in fields.values()}) != 1
                or any(type(f["value"]) not in (float,int) or type(f["stamp"]) not in (float,int)
                       for f in fields.values())
                or any(fields[k]["value"] < 0 for k in ("current","power","voltage","battery_voltage"))
                or fields["output_state_code_v2"]["value"] not in (0.,1.)
                or fields["regulation_code"]["value"] not in (0.,1.)
                or any(fields[k]["value"] <= 0 for k in ("set_voltage_readback_v2","set_current_readback_v2"))
                or len({(f["device_id"],f["key"]) for f in fields.values()}) != len(fields)
                or any(f.get("source") != "esp_native_api" or f.get("source_key") != _EXPOSURE_SOURCES[k]
                       or f.get("native_type") != "SensorState" or f.get("status") != "ok"
                       for k,f in fields.items())):
            rejected += 1
            continue
        gen = fields["current"]["generation"]
        clock = (epoch,gen)
        marks = high_water.get(clock)
        if marks is not None and (consumed <= marks[0] or any(
                fields[k]["stamp"] <= marks[1][k] for k in fields)):
            rejected += 1
            continue
        high_water[clock] = (consumed,{k:f["stamp"] for k,f in fields.items()})
        if sample.get("interrupted") is not False:
            rejected += 1
            continue
        previous = sample
        if not before:
            continue
        a,b=before["fields"],fields
        if (before["process_epoch"] != epoch or before["segment"] != sample["segment"]
                or any(a[k]["generation"] != b[k]["generation"]
                       or (a[k]["device_id"],a[k]["key"]) != (b[k]["device_id"],b[k]["key"])
                       for k in a)):
            rejected += 1
            continue
        deltas=[b[k]["stamp"]-a[k]["stamp"] for k in a]
        consumed_dt=consumed-before["consumed_monotonic"]
        if (any(not 0 < dt <= max_gap_s for dt in deltas)
                or not 0 < consumed_dt <= max_gap_s):
            rejected += 1
            continue
        callback_intervals.append(b["current"]["stamp"]-a["current"]["stamp"])
        consumed_intervals.append(consumed_dt)
        if any(a[k]["value"] != b[k]["value"]
               for k in ("set_voltage_readback_v2","set_current_readback_v2")):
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

    def cadence(values):
        return {"count":len(values),"min_s":min(values,default=None),
                "max_s":max(values,default=None),
                "mean_s":sum(values)/len(values) if values else None}

    return {"observed_on_interval_s":active_s, "estimated_ah":ah, "estimated_wh":wh,
            "accepted_intervals":accepted, "rejected_intervals":rejected,
            "observed_off_intervals":off_intervals, "legacy_unqualified_samples":legacy_samples,
            "consumed_cadence":cadence(consumed_intervals),
            "consumed_current_callback_cadence":cadence(callback_intervals),
            "coverage":"observed_intervals_only", "budget_eligible":False}
