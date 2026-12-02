"""D34 local research-program limits over qualified existing measurements.

This does not replace existing hardware interlocks, RD/BW own stop policies or
900s lease. A missing input is UNKNOWN, not permission to advance a stage.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping, Any


@dataclass(frozen=True)
class LimitObservation:
    status: str
    reason: str
    values: tuple[dict, ...] = ()


def inspect_stage_measurement_limits(
    stage: Mapping[str, Any], samples, *, now_s: float,
    scope: Mapping[str,Any]|None=None,
) -> LimitObservation:
    """Check declared *additional* observation upper bounds, never actuate."""
    limits=stage["limits"]
    requested={key:value for key,value in limits.items()
               if key not in ("max_s","max_sample_gap_s")}
    if not requested:
        return LimitObservation("WITHIN","no_additional_measurement_bounds")
    max_gap=limits.get("max_sample_gap_s")
    if type(max_gap) not in (int,float) or not isfinite(max_gap) or max_gap<=0:
        raise ValueError("measurement limits require explicit source freshness")
    if type(now_s) not in (int,float) or not isfinite(now_s):
        raise ValueError("valid time required")
    if not isinstance(samples,(tuple,list)):
        raise ValueError("qualified observations required")
    checked=[]
    for field,threshold in requested.items():
        sources=(
            ("bw600",) if field.startswith("discharge_")
            else ("native_rd",) if field.startswith("charge_")
            else ("bw600",) if stage["operation"] in ("capacity","bw_discharge")
            else ("native_rd",)
        )
        candidates=[
            sample for sample in samples
            if (isinstance(sample,Mapping) and sample.get("source") in sources
                and sample.get("quality")=="qualified"
                and (scope is None or all(
                    sample.get(key)==scope.get(key)
                    for key in ("session","stage","visit")))
                and type(sample.get("timestamp_s")) in (int,float)
                and isfinite(sample["timestamp_s"])
                and now_s-max_gap<=sample["timestamp_s"]<=now_s
                and isinstance(sample.get("values"),Mapping)
                and type(sample["values"].get(field)) in (int,float)
                and isfinite(sample["values"][field]))
        ]
        if not candidates:
            return LimitObservation("UNKNOWN","stage_limit_source_unavailable",
                                    tuple(checked))
        latest=max(candidates,key=lambda entry:entry["timestamp_s"])
        observed=float(latest["values"][field])
        checked.append({"field":field,"measured":observed,
                        "upper":threshold,"source":latest["source"],
                        "source_reference":latest.get("source_reference")})
        if observed>threshold:
            return LimitObservation("LIMIT_STOP","declared_observed_limit_exceeded",
                                    tuple(checked))
    return LimitObservation("WITHIN","qualified_stage_limits_within",
                            tuple(checked))


__all__=["LimitObservation","inspect_stage_measurement_limits"]
