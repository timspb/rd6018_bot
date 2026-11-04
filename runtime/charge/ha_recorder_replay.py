"""Read-only HA Recorder state-change import with explicit freshness limits.

A state-change record is not a per-sample device heartbeat. This module does
not fetch HA, create controller authority, or infer CC/CV from current/voltage.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import datetime
import math
from typing import Mapping

from runtime.charge.delta_comparison import compare_delta

REQUIRED = ("regulation_code", "output_state_code_v2", "battery_voltage", "current", "temp_ext_v2")
MAX_RECORDS_PER_ENTITY = 150000
MAX_TOTAL_RECORDS = 500000


def _epoch(value: str) -> float:
    if not isinstance(value, str):
        raise ValueError("Recorder timestamps must be explicit ISO strings")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Recorder timestamps require a timezone")
    return parsed.timestamp()


def _series(document: Mapping) -> dict[str, list[tuple[float, float]]]:
    if not isinstance(document, Mapping):
        raise ValueError("Recorder document must be a mapping")
    out = {}
    count = 0
    for key in REQUIRED:
        rows = document.get(key)
        if not isinstance(rows, list) or not rows or len(rows) > MAX_RECORDS_PER_ENTITY:
            raise ValueError(f"missing or oversized Recorder entity: {key}")
        parsed = []
        for entry in rows:
            if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                raise ValueError("Recorder rows must be [ISO timestamp, numeric state]")
            ts, raw = entry
            stamp = _epoch(ts)
            try:
                value = float(raw)
            except (TypeError, ValueError):
                # Unknown/unavailable is not a sample. Retain an invalidation
                # marker instead of bridging gaps with the preceding state.
                value = math.nan
            if not math.isfinite(stamp) or (parsed and stamp <= parsed[-1][0]):
                raise ValueError("Recorder timestamps must be strictly increasing")
            parsed.append((stamp, value))
        out[key] = parsed
        count += len(parsed)
    if count > MAX_TOTAL_RECORDS:
        raise ValueError("Recorder history exceeds bounded input")
    return out


def import_recorder_history(document: Mapping, *, start_iso: str, end_iso: str,
                            step_s: int = 30, max_age_s: Mapping[str, float] | None = None,
                            exploratory: bool = False) -> dict:
    """Reconstruct a bounded grid while retaining per-field state-change age.

    strict mode requires age <= source-specific budgets. Exploratory mode may
    carry old states but each such point is marked inadmissible for fresh-source
    conclusions. The returned points are NOT new physical measurements.
    """
    start, end = _epoch(start_iso), _epoch(end_iso)
    if type(step_s) is not int or not 1 <= step_s <= 3600 or end <= start or end-start > 86400*7:
        raise ValueError("invalid bounded replay window")
    limits = {key: 20.0 for key in REQUIRED}
    if max_age_s is not None:
        if set(max_age_s) - set(REQUIRED):
            raise ValueError("unrecognized Recorder freshness key")
        for key, value in max_age_s.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("invalid Recorder age budget")
            limits[key] = float(value)
    series = _series(document)
    timestamps = {key: [entry[0] for entry in entries] for key, entries in series.items()}
    samples = []
    rejected = {}
    max_ages = {key: 0.0 for key in REQUIRED}
    for number in range(int((end-start)//step_s)+1):
        t = start + number*step_s
        fields = {}
        ages = {}
        missing = []
        for key in REQUIRED:
            index = bisect_right(timestamps[key], t)-1
            if index < 0:
                missing.append(key)
                continue
            stamp, val = series[key][index]
            age = max(0.0,t-stamp)
            fields[key] = val
            ages[key] = age
            max_ages[key] = max(max_ages[key],age)
            if not math.isfinite(val) or age > limits[key]:
                missing.append(key)
        if missing:
            for key in missing:
                rejected[key] = rejected.get(key,0)+1
            if not exploratory:
                continue
        output = fields.get("output_state_code_v2")
        mode = fields.get("regulation_code")
        if output != 1 or mode not in (0,1):
            continue
        if any(not math.isfinite(fields.get(key,math.nan)) for key in ("battery_voltage","current","temp_ext_v2")):
            continue
        samples.append({"at_s": t-start,"mode": "cc" if mode==1 else "cv",
                        "voltage_v": fields["battery_voltage"],"current_a": fields["current"],
                        "temperature_c": fields["temp_ext_v2"],
                        "provenance": "ha_recorder_state_change_carry_forward",
                        "age_s": ages, "freshness_admissible": not missing})
    return {"schema_version":1,"source":"ha_recorder_export", "physical_actuation":False,
            "start_iso": start_iso,"end_iso":end_iso,"step_s":step_s,
            "freshness_policy":"exploratory" if exploratory else "strict_state_change_age",
            "limits_s":limits,"sample_count":len(samples),"rejected_per_field":rejected,
            "max_observed_age_s":max_ages,"samples":samples}


def compare_recorder_history(document: Mapping, *, start_iso: str, end_iso: str,
                             step_s: int = 30,max_age_s: Mapping[str,float] | None = None,
                             exploratory: bool = False) -> dict:
    imported = import_recorder_history(document,start_iso=start_iso,end_iso=end_iso,
                                      step_s=step_s,max_age_s=max_age_s,exploratory=exploratory)
    if not exploratory:
        # Do not bridge missing/rejected intervals: analyzer continuity is not
        # established across gaps, so skip comparisons pending source proof.
        comparison = None
    else:
        comparison = compare_delta(imported["samples"])
    return {"source":imported["source"],"physical_actuation":False,
            "freshness_policy":imported["freshness_policy"],
            "sample_count":imported["sample_count"],
            "freshness_admissible_samples":sum(s["freshness_admissible"] for s in imported["samples"]),
            "rejected_per_field":imported["rejected_per_field"],
            "max_observed_age_s":imported["max_observed_age_s"],
            "comparison_exploratory_only": bool(exploratory),
            "comparison":comparison}
