"""On-demand D01 passive terminal observations from existing ESP Native RD.

The model does not infer SOC, battery SOH, self-discharge, or the absence
of external loads from RD Output OFF.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any,Mapping

from application.research_program_observation import rd_native_observation
from runtime.telemetry.native_observation import qualify_native_fields
from rd6018_telemetry import DEFAULT_CRITICAL_MAX_SKEW_S


@dataclass(frozen=True)
class PassiveRdD01:
    battery_id:str
    registry_snapshot:str
    measured_at_s:float
    voltage_v:float
    current_a:float
    external_temp_c:float
    native_epoch:str
    source_stamp_s:float
    output_off_reference:str

    def __post_init__(self):
        if (not self.battery_id or not self.registry_snapshot
                or not self.native_epoch.startswith("esp_native_generation:")
                or not self.output_off_reference.startswith("esp_native_r18_off:")
                or any(type(x) not in (int,float) or not isfinite(x) for x in (
                    self.measured_at_s,self.voltage_v,self.current_a,
                    self.external_temp_c,self.source_stamp_s))
                or self.measured_at_s<=0 or self.voltage_v<=0):
            raise ValueError("unqualified passive RD D01 observation")


@dataclass(frozen=True)
class PassiveRdD01Comparison:
    status:str
    delta_v:float|None=None
    delta_temp_c:float|None=None
    elapsed_s:float|None=None


def qualify_passive_rd_d01(
        live:Mapping[str,Any], *,
        battery_id:str,registry_snapshot:str,
        now_monotonic:float,measured_at_s:float)->PassiveRdD01|None:
    if not isinstance(live,Mapping):
        return None
    measured=rd_native_observation(live,now_monotonic=now_monotonic)
    if measured is None or measured.get("quality")!="qualified":
        return None
    values=measured["values"]
    native_map,valid=qualify_native_fields(
        live,fields={"output_state_code_v2":"output_state_code_v2"},
        now_monotonic=now_monotonic)
    output=native_map["output_state_code_v2"]
    if (not valid or output["value"]!=0
            or measured["source_epoch"]!=(
                "esp_native_generation:"+str(output["generation"]))
            or abs(float(measured["timestamp_s"])-float(output["stamp"]))
                >DEFAULT_CRITICAL_MAX_SKEW_S):
        return None
    try:
        return PassiveRdD01(
            battery_id=battery_id,registry_snapshot=registry_snapshot,
            measured_at_s=float(measured_at_s),
            voltage_v=float(values["battery_voltage_v"]),
            current_a=float(values["current_a"]),
            external_temp_c=float(values["temperature_c"]),
            native_epoch=measured["source_epoch"],
            source_stamp_s=float(measured["timestamp_s"]),
            output_off_reference=(
                "esp_native_r18_off:"+str(output["generation"])+":"+
                str(output["stamp"])),
        )
    except (ValueError,TypeError,KeyError,OverflowError):
        return None


def compare_passive_rd_d01(
        first:PassiveRdD01|None,
        second:PassiveRdD01)->PassiveRdD01Comparison:
    if not isinstance(second,PassiveRdD01):
        raise ValueError("qualified latest D01 snapshot required")
    if first is None:
        return PassiveRdD01Comparison("BASELINE_ONLY")
    if (not isinstance(first,PassiveRdD01)
            or first.battery_id!=second.battery_id
            or first.registry_snapshot!=second.registry_snapshot):
        return PassiveRdD01Comparison("REGISTERED_IDENTITY_CHANGED")
    if first.measured_at_s>=second.measured_at_s:
        return PassiveRdD01Comparison("CLOCK_NOT_FORWARD")
    return PassiveRdD01Comparison(
        "MEASURED_RD_OFF_DELTA_ONLY",
        second.voltage_v-first.voltage_v,
        second.external_temp_c-first.external_temp_c,
        second.measured_at_s-first.measured_at_s)


__all__=[
    "PassiveRdD01","PassiveRdD01Comparison",
    "qualify_passive_rd_d01","compare_passive_rd_d01",
]
