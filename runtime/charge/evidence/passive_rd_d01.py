"""D34.36 qualified source timestamps for D01, not operator request clocks.

Two clicks can read the SAME hardware callback. The persisted immutable native
reading key prevents false dynamics. Cross-process/connection generations are
preserved as evidence but not used for a monotonic time difference. No
chemistry, SOC, recovery, load or apparatus control decisions live here.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from json import dumps
from math import isfinite
from typing import Any,Mapping
from uuid import uuid4

from application.research_program_observation import rd_native_observation
from runtime.telemetry.native_observation import qualify_native_fields
from rd6018_telemetry import DEFAULT_CRITICAL_MAX_SKEW_S


# Deliberately new after a Python process restart. A connection generation
# alone is not proof of continuity of a host monotonic clock.
_PROCESS_EPOCH=uuid4().hex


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
    # Defaults preserve D34.35 archived rows without inventing their source
    # identity. Such rows remain visible but have NO provable D01 trend.
    reading_identity:str=""
    source_identity:str=""
    process_epoch:str=""
    voltage_source_stamp_s:float|None=None
    temperature_source_stamp_s:float|None=None
    battery_instance_id:str=""

    def __post_init__(self):
        if (not self.battery_id or not self.registry_snapshot
                or not self.native_epoch.startswith("esp_native_generation:")
                or not self.output_off_reference.startswith("esp_native_r18_off:")
                or any(type(x) not in (int,float) or not isfinite(x) for x in (
                    self.measured_at_s,self.voltage_v,self.current_a,
                    self.external_temp_c,self.source_stamp_s))
                or self.measured_at_s<=0 or self.voltage_v<=0):
            raise ValueError("unqualified passive RD D01 observation")
        for value in (self.voltage_source_stamp_s,self.temperature_source_stamp_s):
            if value is not None and (type(value) not in (int,float)
                                      or not isfinite(value)):
                raise ValueError("native sample time must be finite")


@dataclass(frozen=True)
class PassiveRdD01Comparison:
    status:str
    delta_v:float|None=None
    delta_temp_c:float|None=None
    elapsed_s:float|None=None


def _fingerprint(value:Any)->str:
    return sha256(dumps(value,sort_keys=True,separators=(",",":"),
                        ensure_ascii=True).encode("ascii")).hexdigest()


def qualify_passive_rd_d01(
        live:Mapping[str,Any], *,
        battery_id:str,registry_snapshot:str,
        now_monotonic:float,measured_at_s:float,
        battery_instance_id:str="")->PassiveRdD01|None:
    """One already-produced U/I/T Native callback + qualified R18=OFF.

    The voltage-channel *hardware callback stamp*, not Telegram click time,
    is the only interval source. Four channel identities must be stable for
    any later numerical comparison.
    """
    if not isinstance(live,Mapping):
        return None
    measured=rd_native_observation(live,now_monotonic=now_monotonic)
    if measured is None or measured.get("quality")!="qualified":
        return None
    fields={
        "battery_voltage":"battery_voltage","current":"current",
        "temp_ext":"temp_ext",
        "output_state_code_v2":"output_state_code_v2",
    }
    source,valid=qualify_native_fields(
        live,fields=fields,now_monotonic=now_monotonic)
    if not valid:
        return None
    output=source["output_state_code_v2"]
    voltage=source["battery_voltage"]
    temp=source["temp_ext"]
    if (output["value"]!=0
            or measured["source_epoch"]!=(
                "esp_native_generation:"+str(output["generation"]))
            or abs(float(measured["timestamp_s"])-float(output["stamp"]))
                >DEFAULT_CRITICAL_MAX_SKEW_S):
        return None
    identity=tuple(
        (name,source[name]["device_id"],source[name]["key"])
        for name in sorted(fields))
    source_identity=_fingerprint(identity)
    # This survives a bot restart: a cached duplicate callback in the same
    # Native generation and the same source identity remains the SAME reading.
    reading_identity=_fingerprint(
        (measured["source_epoch"],source_identity,voltage["stamp"]))
    try:
        return PassiveRdD01(
            battery_id=battery_id,registry_snapshot=registry_snapshot,
            measured_at_s=float(measured_at_s),
            voltage_v=float(measured["values"]["battery_voltage_v"]),
            current_a=float(measured["values"]["current_a"]),
            external_temp_c=float(measured["values"]["temperature_c"]),
            native_epoch=measured["source_epoch"],
            source_stamp_s=float(measured["timestamp_s"]),
            output_off_reference=(
                "esp_native_r18_off:"+str(output["generation"])+":"+
                str(output["stamp"])),
            reading_identity=reading_identity,source_identity=source_identity,
            process_epoch=_PROCESS_EPOCH,
            battery_instance_id=battery_instance_id,
            voltage_source_stamp_s=float(voltage["stamp"]),
            temperature_source_stamp_s=float(temp["stamp"]),
        )
    except (ValueError,TypeError,KeyError,OverflowError):
        return None


def compare_passive_rd_d01(
        first:PassiveRdD01|None,second:PassiveRdD01
        )->PassiveRdD01Comparison:
    if not isinstance(second,PassiveRdD01):
        raise ValueError("qualified latest D01 snapshot required")
    if first is None:
        return PassiveRdD01Comparison("BASELINE_ONLY")
    if (not isinstance(first,PassiveRdD01)
            or first.battery_id!=second.battery_id):
        return PassiveRdD01Comparison("REGISTERED_IDENTITY_CHANGED")
    # New rows use stable physical-instance attribution across harmless
    # registry edits. Legacy rows cannot be assigned retroactively: for
    # those retain the strict historic snapshot comparison.
    if first.battery_instance_id and second.battery_instance_id:
        if first.battery_instance_id!=second.battery_instance_id:
            return PassiveRdD01Comparison("REGISTERED_IDENTITY_CHANGED")
    elif first.registry_snapshot!=second.registry_snapshot:
        return PassiveRdD01Comparison("REGISTERED_IDENTITY_CHANGED")
    if not (first.reading_identity and second.reading_identity):
        return PassiveRdD01Comparison("LEGACY_PROVENANCE_UNKNOWN")
    if first.reading_identity==second.reading_identity:
        return PassiveRdD01Comparison("SAME_NATIVE_VOLTAGE_SAMPLE")
    if (not first.source_identity or
            first.source_identity!=second.source_identity):
        return PassiveRdD01Comparison("NATIVE_SOURCE_CHANGED")
    if first.native_epoch!=second.native_epoch:
        return PassiveRdD01Comparison("NATIVE_GENERATION_CHANGED")
    if (not first.process_epoch or
            first.process_epoch!=second.process_epoch):
        return PassiveRdD01Comparison("PROCESS_CLOCK_EPOCH_CHANGED")
    if (first.voltage_source_stamp_s is None
            or second.voltage_source_stamp_s is None
            or second.voltage_source_stamp_s<=first.voltage_source_stamp_s):
        return PassiveRdD01Comparison("NATIVE_SAMPLE_TIME_NOT_FORWARD")
    if second.measured_at_s<first.measured_at_s:
        return PassiveRdD01Comparison("OPERATOR_WALL_CLOCK_REVERSED")
    interval=second.voltage_source_stamp_s-first.voltage_source_stamp_s
    delta_temp=None
    if (first.temperature_source_stamp_s is not None
            and second.temperature_source_stamp_s is not None
            and second.temperature_source_stamp_s>
                first.temperature_source_stamp_s):
        delta_temp=second.external_temp_c-first.external_temp_c
    return PassiveRdD01Comparison(
        "MEASURED_RD_OFF_DELTA_ONLY",
        second.voltage_v-first.voltage_v,
        delta_temp,interval)


__all__=[
    "PassiveRdD01","PassiveRdD01Comparison",
    "qualify_passive_rd_d01","compare_passive_rd_d01",
]
