"""Optional electronic-load contract. No transport, command or lifecycle owner.

The existing ExecutionPort must eventually serialize source/load operations.
These read-only values are not physical authorization. FX capability and
electrical qualification remain unknown until actual equipment is received.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Protocol

from runtime.output.bridge.snapshot import HardwareSnapshot


def _number(value: object) -> bool:
    return type(value) in (int, float) and isfinite(value)


@dataclass(frozen=True)
class LoadCapabilities:
    device_id: str
    model: str
    firmware: str
    cc: bool
    measured_current: bool
    cutoff_readback: bool
    kelvin_voltage: bool
    external_temperature: bool
    off_streaming: bool
    counters_ah_wh: bool
    # Limits are measured/qualified inputs, not defaults or DK specifications.
    max_current_a: float
    max_power_w: float
    min_cutoff_v: float
    max_cutoff_v: float

    def __post_init__(self) -> None:
        if not all(isinstance(v, str) and v.strip() for v in
                   (self.device_id, self.model, self.firmware)):
            raise ValueError("load identity required")
        flags = (self.cc, self.measured_current, self.cutoff_readback,
                 self.kelvin_voltage, self.external_temperature,
                 self.off_streaming, self.counters_ah_wh)
        if any(type(v) is not bool for v in flags):
            raise ValueError("explicit capability discovery required")
        values = (self.max_current_a, self.max_power_w,
                  self.min_cutoff_v, self.max_cutoff_v)
        if not all(_number(v) and v > 0 for v in values) or self.min_cutoff_v > self.max_cutoff_v:
            raise ValueError("invalid load envelope")


@dataclass(frozen=True)
class LoadObservation:
    device_id: str
    source: str
    timestamp_s: float
    running: bool | None
    current_a: float | None
    kelvin_v: float | None
    temperature_c: float | None
    actual_cutoff_v: float | None
    delivered_ah: float | None
    delivered_wh: float | None
    # This is independent verified OFF evidence, not DP104/ACK.
    off_verified: bool = False


class LoadProvider(Protocol):
    async def discover(self) -> LoadCapabilities | None: ...
    async def read_snapshot(self) -> LoadObservation: ...


@dataclass(frozen=True)
class DischargeRequest:
    current_a: float
    cutoff_v: float
    maximum_seconds: float
    maximum_ah: float
    maximum_wh: float

    def __post_init__(self) -> None:
        if not all(_number(v) and v > 0 for v in (
            self.current_a, self.cutoff_v, self.maximum_seconds,
            self.maximum_ah, self.maximum_wh,
        )):
            raise ValueError("explicit finite discharge bounds required")


def _fresh(timestamp: object, now: float, maximum_age: float) -> bool:
    return (_number(timestamp) and _number(now) and _number(maximum_age)
            and maximum_age > 0 and 0 <= now - timestamp <= maximum_age)


def _source_off(source: HardwareSnapshot | None, *, verified: bool,
                now_s: float, maximum_age_s: float, tolerance_a: float) -> bool:
    return (verified is True and source is not None
            and source.connection_state == "connected"
            and _fresh(source.timestamp, now_s, maximum_age_s)
            and source.output_state is False
            and _number(source.measured_current)
            and _number(tolerance_a) and tolerance_a >= 0
            and abs(source.measured_current) <= tolerance_a)


def _named(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def source_start_problem(*, load_expected: bool, load: LoadObservation | None,
                         electrical_qualification: bool, discharge_requested: bool,
                         now_s: float, maximum_age_s: float,
                         off_current_tolerance_a: float) -> str | None:
    """Optional-load side of source START preflight, not a new START owner.

    No device dependency when the load is physically absent. When installed,
    absent/unknown observation cannot be interpreted as OFF.
    """
    if discharge_requested is not False:
        return "conflicting_power_request"
    if load_expected is False:
        return None if load is None else "unexpected_load"
    if load_expected is not True or electrical_qualification is not True:
        return "physical_qualification_unknown"
    if (load is None or not _named(load.device_id) or not _named(load.source)
            or not _fresh(load.timestamp_s, now_s, maximum_age_s)
            or load.running is not False or load.off_verified is not True
            or not _number(load.current_a) or not _number(off_current_tolerance_a)
            or off_current_tolerance_a < 0
            or abs(load.current_a) > off_current_tolerance_a):
        return "load_off_unverified"
    return None


def load_start_problem(
    request: DischargeRequest, *, capability: LoadCapabilities | None,
    load: LoadObservation | None, source: HardwareSnapshot | None,
    source_off_verified: bool, source_session_active: bool,
    electrical_qualification: bool, now_s: float, maximum_age_s: float,
    off_current_tolerance_a: float,
) -> str | None:
    """Return a read-only preflight problem, never an actuation permission.

    The caller must hold the existing execution owner and establish physical
    OFF/backfeed qualification separately; this function cannot establish it.
    """
    if capability is None or load is None:
        return "load_unavailable"
    if electrical_qualification is not True:
        return "physical_qualification_unknown"
    if not (capability.cc and capability.measured_current and
            capability.cutoff_readback and capability.kelvin_voltage and
            capability.external_temperature and capability.counters_ah_wh):
        return "load_capability_incomplete"
    if not (_number(off_current_tolerance_a) and off_current_tolerance_a >= 0):
        return "invalid_off_tolerance"
    if source_session_active is not False or source_off_verified is not True:
        return "source_not_released"
    if not _source_off(source, verified=source_off_verified, now_s=now_s,
                       maximum_age_s=maximum_age_s, tolerance_a=off_current_tolerance_a):
        return "source_off_unverified"
    if (load.device_id != capability.device_id or not _named(load.source)
            or not _fresh(load.timestamp_s, now_s, maximum_age_s)):
        return "load_data_invalid"
    if (load.running is not False or load.off_verified is not True
            or not _number(load.current_a)
            or abs(load.current_a) > off_current_tolerance_a):
        return "load_off_unverified"
    if not all(_number(v) for v in (load.kelvin_v, load.temperature_c,
                                   load.delivered_ah, load.delivered_wh)):
        return "load_data_invalid"
    if load.delivered_ah < 0 or load.delivered_wh < 0:
        return "load_data_invalid"
    if not (capability.min_cutoff_v <= request.cutoff_v <= capability.max_cutoff_v
            and request.current_a <= capability.max_current_a
            and load.kelvin_v > request.cutoff_v
            and load.kelvin_v * request.current_a <= capability.max_power_w):
        return "load_envelope_exceeded"
    return None


def load_running_problem(
    request: DischargeRequest, *, capability: LoadCapabilities,
    previous: LoadObservation, current: LoadObservation, started_at_s: float,
    initial_ah: float, initial_wh: float, now_s: float, maximum_age_s: float,
    source: HardwareSnapshot | None, source_off_verified: bool,
    sensors_agree: bool, safety_ok: bool, off_current_tolerance_a: float,
    current_tolerance_a: float, cutoff_tolerance_v: float,
) -> str | None:
    """Validate consecutive measured samples for the future existing owner.

    On any problem the owner must use verified OFF/containment. A cutoff/limit
    is not an assertion of complete C20. No timers or integration are owned here.
    """
    if safety_ok is not True or not _source_off(
            source, verified=source_off_verified, now_s=now_s,
            maximum_age_s=maximum_age_s, tolerance_a=off_current_tolerance_a):
        return "safety_stop"
    if sensors_agree is not True:
        return "sensor_disagreement"
    if not all(_number(v) for v in (
        started_at_s, initial_ah, initial_wh, cutoff_tolerance_v, current_tolerance_a,
        previous.timestamp_s, previous.delivered_ah, previous.delivered_wh,
        current.timestamp_s, current.delivered_ah, current.delivered_wh,
        current.kelvin_v, current.current_a, current.temperature_c,
        current.actual_cutoff_v,
    )):
        return "data_invalid"
    if (not _fresh(current.timestamp_s, now_s, maximum_age_s)
            or not 0 < current.timestamp_s - previous.timestamp_s <= maximum_age_s
            or current.device_id != capability.device_id
            or previous.device_id != capability.device_id
            or not _named(current.source) or current.source != previous.source
            or not 0 <= started_at_s <= previous.timestamp_s
            or not 0 <= initial_ah <= previous.delivered_ah <= current.delivered_ah
            or not 0 <= initial_wh <= previous.delivered_wh <= current.delivered_wh
            or cutoff_tolerance_v < 0 or current_tolerance_a < 0
            or current.kelvin_v < 0 or current.current_a < 0):
        return "data_invalid"
    if abs(current.actual_cutoff_v - request.cutoff_v) > cutoff_tolerance_v:
        return "cutoff_readback_mismatch"
    if (current.current_a > capability.max_current_a
            or current.current_a > request.current_a + current_tolerance_a
            or current.kelvin_v * current.current_a > capability.max_power_w):
        return "safety_stop"
    if current.kelvin_v <= request.cutoff_v:
        return "cutoff_reached"
    if (now_s - started_at_s >= request.maximum_seconds
            or current.delivered_ah - initial_ah >= request.maximum_ah
            or current.delivered_wh - initial_wh >= request.maximum_wh):
        return "limit_stop"
    if current.running is not True:
        return "unexpected_load_off"
    if abs(current.current_a - request.current_a) > current_tolerance_a:
        return "cc_not_established"
    return None
