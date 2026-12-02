"""D34 read-only adapters to qualified LOCAL owners (not D33).

They never issue RD/BW/XH commands, poll a competing transport, or create
history. The existing charge session, D18 BW reducer and SG store own inputs.
"""
from __future__ import annotations

from math import isfinite
from typing import Any, Mapping

from runtime.telemetry.native_observation import qualify_native_fields
from runtime.discharge.offline_monitor import DischargeTick
from runtime.discharge.samples import sample_proven
from battery_diagnostics import SpecificGravityMeasurement


def rd_native_observation(live: Mapping[str,Any], *, now_monotonic:float):
    if not isinstance(live,Mapping):
        return None
    fields={"battery_voltage":"battery_voltage","current":"current",
            "temp_ext":"temp_ext"}
    raw,qualified=qualify_native_fields(
        live,fields=fields,now_monotonic=now_monotonic)
    if not qualified:
        return None
    cohort={(v["generation"]) for v in raw.values()}
    if len(cohort)!=1:
        return None
    return {"source":"native_rd","quality":"qualified",
            "timestamp_s":max(v["stamp"] for v in raw.values()),
            "values":{"voltage_v":raw["battery_voltage"]["value"],
                      "current_a":raw["current"]["value"],
                      "temperature_c":raw["temp_ext"]["value"]},
            "source_reference":f"esp_native_generation:{next(iter(cohort))}"}


def bw_discharge_observation(tick:DischargeTick):
    """Derive signed discharge integrals ONLY from the original D18 reducer."""
    if (not isinstance(tick,DischargeTick)
            or tick.attempt.qualified_coverage is not True):
        return None
    sample=tick.attempt.last_sample
    if sample is None or sample_proven(sample) is not True:
        return None
    return {"source":"bw600","quality":"qualified",
            "timestamp_s":sample.monotonic_s,
            "values":{"voltage_v":sample.voltage_v,
                      "current_a":sample.current_a,
                      "temperature_c":sample.battery_temperature_c,
                      "discharge_ah":tick.attempt.observed_ah,
                      "discharge_wh":tick.attempt.observed_wh},
            "source_reference":sample.source_reference,
            "source_epoch":sample.epoch,"source_sequence":sample.sequence}


def operator_sg_observation(measurement:SpecificGravityMeasurement, *,
                            battery_id:str, now_wall_s:float,
                            now_monotonic:float, max_age_s:float):
    """Convert existing SG wall-time record into local event-time context.

    Age is method-defined and bounded; no fresh reading is fabricated.
    The original battery-specific SG table remains the only store.
    """
    if not isinstance(measurement,SpecificGravityMeasurement) or measurement.battery_id!=battery_id:
        return None
    if (any(type(x) not in (int,float) or not isfinite(x)
            for x in (now_wall_s,now_monotonic,max_age_s))
            or max_age_s<=0):
        return None
    age=now_wall_s-measurement.measured_at
    if age<0 or age>max_age_s:
        return None
    values={f"sg_cell_{i}":float(value) for i,value in
            enumerate(measurement.cells,1) if value is not None}
    if not values:
        return None
    return {"source":"operator","quality":"qualified",
            "timestamp_s":now_monotonic-age,"values":values,
            "source_reference":f"manual_sg:{battery_id}:{measurement.measured_at}"}


__all__=["rd_native_observation","bw_discharge_observation",
         "operator_sg_observation"]
