"""Read-only HA Recorder state-change import with explicit freshness limits.

A state-change record is not a per-sample device heartbeat. This module does
not fetch HA, create controller authority, or infer CC/CV from current/voltage.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import datetime
import math
from typing import Mapping

from runtime.replay.delta_comparison import compare_delta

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


def _series(document: Mapping, *, detail: str = "state_change") -> dict[str, list[tuple[float, float]]]:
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
            if not isinstance(entry, (tuple, list)):
                raise ValueError("invalid Recorder row")
            if detail == "full_updates":
                if len(entry) != 3:
                    raise ValueError("full Recorder rows require [last_updated,last_changed,state]")
                ts, changed_at, raw = entry
                changed_epoch = _epoch(changed_at)
                stamp = _epoch(ts)
                if changed_epoch > stamp + 1e-3:
                    raise ValueError("last_changed cannot postdate last_updated")
            else:
                if len(entry) != 2:
                    raise ValueError("minimal Recorder rows require [timestamp,state]")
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
                            exploratory: bool = False,
                            detail: str = "state_change") -> dict:
    """Reconstruct a bounded grid while retaining per-field state-change age.

    strict mode requires age <= source-specific budgets. Exploratory mode may
    carry old states but each such point is marked inadmissible for fresh-source
    conclusions. The returned points are NOT new physical measurements.
    """
    if detail not in {"state_change", "full_updates"}:
        raise ValueError("unsupported Recorder detail mode")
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
    series = _series(document, detail=detail)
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
                        "provenance": ("ha_recorder_full_last_updated" if detail == "full_updates"
                                       else "ha_recorder_state_change_carry_forward"),
                        "age_s": ages, "freshness_admissible": not missing})
    return {"schema_version":1,"source":"ha_recorder_export", "physical_actuation":False,
            "start_iso": start_iso,"end_iso":end_iso,"step_s":step_s,
            "freshness_policy":("exploratory" if exploratory else
                               "strict_recorder_update_age" if detail=="full_updates"
                               else "strict_state_change_age"),
            "detail":detail,"hardware_freshness_independently_verified":False,
            "limits_s":limits,"sample_count":len(samples),"rejected_per_field":rejected,
            "max_observed_age_s":max_ages,"samples":samples}


def compare_recorder_history(document: Mapping, *, start_iso: str, end_iso: str,
                             step_s: int = 30,max_age_s: Mapping[str,float] | None = None,
                             exploratory: bool = False,
                             detail: str = "state_change") -> dict:
    imported = import_recorder_history(document,start_iso=start_iso,end_iso=end_iso,
                                      step_s=step_s,max_age_s=max_age_s,
                                      exploratory=exploratory,detail=detail)
    # Allow a coherent ON prefix to terminate at a recorded OFF transition;
    # never demand charge samples after Output became OFF.
    coherent = imported["samples"]
    full_contiguous = (detail == "full_updates" and bool(coherent)
                       and coherent[0]["at_s"] == 0
                       and all(point["freshness_admissible"] for point in coherent)
                       and all(abs(coherent[idx]["at_s"] - coherent[idx-1]["at_s"] - step_s) < 1e-6
                               for idx in range(1,len(coherent))))
    if full_contiguous:
        next_at = _epoch(start_iso) + coherent[-1]["at_s"] + step_s
        if next_at <= _epoch(end_iso):
            # A truncated ON run means a freshness gap, not an OFF termination.
            output_rows = _series(document, detail=detail)["output_state_code_v2"]
            output_times = [stamp for stamp, _ in output_rows]
            index = bisect_right(output_times, next_at) - 1
            next_output = output_rows[index][1] if index >= 0 else math.nan
            if next_output != 0:
                full_contiguous = False
    if not exploratory and not full_contiguous:
        # Missing source updates prohibit carrying analyzer state through gaps.
        comparison = None
    else:
        comparison = compare_delta(imported["samples"])
    return {"source":imported["source"],"physical_actuation":False,
            "detail":detail,
            "hardware_freshness_independently_verified":False,
            "freshness_policy":imported["freshness_policy"],
            "sample_count":imported["sample_count"],
            "freshness_admissible_samples":sum(s["freshness_admissible"] for s in imported["samples"]),
            "rejected_per_field":imported["rejected_per_field"],
            "max_observed_age_s":imported["max_observed_age_s"],
            "comparison_exploratory_only": bool(exploratory) or not full_contiguous,
            "comparison_is_HA_recorded_update_evidence":bool(full_contiguous),
            "comparison":comparison}
