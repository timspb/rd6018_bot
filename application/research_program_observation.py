"""D34 read-only adapters to existing local RD/D18/SG owners.

Never create a sensor poller, change physical state or use D33 for decisions.
Read only already-qualified Native reports, D18 ticks and recorded manual SG.
"""
from __future__ import annotations

from math import isfinite
from typing import Any, Mapping

from runtime.telemetry.native_observation import qualify_native_fields
from runtime.discharge.offline_monitor import DischargeTick
from runtime.discharge.samples import sample_proven
from battery_diagnostics import SpecificGravityMeasurement

# Existing recovery exposure projection qualifies exactly these native reports,
# including mode, setpoints, raw protection and independent output R18.
from runtime.telemetry.accumulator import recovery_exposure_sample


def _scope(session_id, stage_id, visit):
    if session_id is None and stage_id is None and visit is None:
        return {}
    if (type(session_id) is not str or not session_id
            or type(stage_id) is not str or not stage_id
            or type(visit) is not int or visit < 1):
        raise ValueError("session, stage and positive visit must be bound together")
    return {"session": session_id, "stage": stage_id, "visit": visit}


def rd_native_observation(live: Mapping[str,Any], *, now_monotonic:float,
                          session_id=None, stage_id=None, visit=None):
    """Project actual battery and output channels without conflating them.

    Minimal numeric U/I/T remain available when independently qualified.
    Regulation mode, setpoints, output and protection appear only when the
    EXISTING full exposure qualification succeeds. No raw/cached fallback.
    """
    if not isinstance(live,Mapping):
        return None
    scope=_scope(session_id,stage_id,visit)
    fields={"battery_voltage":"battery_voltage","current":"current",
            "temp_ext":"temp_ext"}
    raw,qualified=qualify_native_fields(
        live,fields=fields,now_monotonic=now_monotonic)
    if not qualified or len({v["generation"] for v in raw.values()})!=1:
        return None
    generation=raw["current"]["generation"]
    values={
        "battery_voltage_v":raw["battery_voltage"]["value"],
        "voltage_v":raw["battery_voltage"]["value"],  # historical alias
        "current_a":raw["current"]["value"],
        "temperature_c":raw["temp_ext"]["value"],
    }
    source_stamp=max(v["stamp"] for v in raw.values())
    observation={
        "source":"native_rd","quality":"qualified",
        "timestamp_s":source_stamp,"values":values,
        "source_reference":f"esp_native_generation:{generation}",
        "source_epoch":f"esp_native_generation:{generation}",
        **scope,
    }
    report=recovery_exposure_sample(
        live,segment=(session_id,stage_id,visit) if scope else ("rd",),
        now_monotonic=now_monotonic)
    if report["valid"] and not report["interrupted"]:
        fields=report["fields"]
        if fields["current"]["generation"]!=generation:
            return observation
        mode=fields["regulation_code"]["value"]
        output=fields["output_state_code_v2"]["value"]
        values.update({
            "output_voltage_v":fields["voltage"]["value"],
            "output_power_w":fields["power"]["value"],
            "set_voltage_v":fields["set_voltage_readback_v2"]["value"],
            "set_current_a":fields["set_current_readback_v2"]["value"],
            "regulation_code":mode,     # 0 = CV; 1 = CC, per canonical decoder
            "is_cv":1. if mode==0 else 0.,
            "is_cc":1. if mode==1 else 0.,
            "output_on":output,
            "protection_code":fields["protection_code"]["value"],
        })
        observation["timestamp_s"]=max(x["stamp"] for x in fields.values())
        observation["exposure_reference"]={
            "segment":report["segment"],
            "process_epoch":report["process_epoch"],
            "native_generation":generation,
        }
        # The RD's lifetime Ah/Wh counters are NOT per-stage dose.
        # Accept them only when their own Native provenance is coherent.
        counters,ok=qualify_native_fields(
            live,fields={"ah":"ah","wh":"wh"},
            now_monotonic=now_monotonic)
        if ok and {x["generation"] for x in counters.values()}=={generation}:
            values.update({
                "rd_counter_ah":counters["ah"]["value"],
                "rd_counter_wh":counters["wh"]["value"],
            })
    return observation


def bw_discharge_observation(tick:DischargeTick, *,
                             session_id=None,stage_id=None,visit=None):
    """Use exact D18 current/energy integrals, not a new accumulator."""
    scope=_scope(session_id,stage_id,visit)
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
            "source_epoch":sample.epoch,"source_sequence":sample.sequence,
            "discharge_session":tick.attempt.session_id,
            **scope}


def operator_sg_observation(measurement:SpecificGravityMeasurement, *,
                            battery_id:str, now_wall_s:float,
                            now_monotonic:float, max_age_s:float,
                            session_id=None,stage_id=None,visit=None):
    """Typed existing battery-specific, cell-specific manual SG evidence.

    The sample temperature is retained but no universal correction or claim
    of full SOC is generated.
    """
    scope=_scope(session_id,stage_id,visit)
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
            "source_reference":f"manual_sg:{battery_id}:{measurement.measured_at}",
            "source_epoch":f"manual_sg:{battery_id}:{measurement.measured_at}",
            "battery_id":battery_id,
            "sample_temperature_c":measurement.temperature_c,
            "measured_at_wall_s":measurement.measured_at,
            "source_method":measurement.source,
            **scope}


__all__=["rd_native_observation","bw_discharge_observation",
         "operator_sg_observation"]
