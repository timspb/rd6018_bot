"""Observed post-OFF voltage segments, not inferred isolation or chemical SOC."""
from __future__ import annotations
from dataclasses import dataclass, replace
import math
from rd6018_telemetry import as_bool
from runtime.telemetry.native_observation import qualify_native_fields
from signal_analyzer import SignalAnalyzerConfig

_FIELDS = {key:key for key in ("battery_voltage","current","temp_ext","output_state_code_v2")}
# Existing analyzer observation-gap bound, not a physical relaxation threshold.
_MAX_GAP_S = SignalAnalyzerConfig().main_imin_max_gap_s


@dataclass(frozen=True)
class RelaxationObservation:
    reason: str
    native_fresh: bool
    observed_off: bool | None = None
    sample_count: int = 0
    observed_span_s: float | None = None
    first_voltage_v: float | None = None
    last_voltage_v: float | None = None
    voltage_drop_v: float | None = None
    temperature_change_c: float | None = None
    # Neither R18 nor a pair of U/I/T samples proves continuous isolation.
    continuous_off_proven: bool = False
    isolated_rest_proven: bool = False
    terminal_voltage_qualified: bool = False


@dataclass(frozen=True)
class RelaxationCursor:
    identity: tuple
    stamps: tuple[float, ...]
    first_stamp: float
    first_voltage_v: float
    first_temperature_c: float
    count: int
    uninterrupted: bool = True


def observe_relaxation(previous, live, *, identity, now_monotonic,
                       interrupted=False, after_monotonic=None):
    """One existing native snapshot. No new read, timing or safety authority.

    Start at the first qualified OFF sample, not a guessed OFF command time.
    Each callback must advance; invalid or missing intervals break continuity.
    R33 OFF calibration and external-load isolation are still unestablished.
    """
    def invalid(reason, fresh=False, off=None):
        cursor=replace(previous,uninterrupted=False) if previous is not None else None
        return cursor,RelaxationObservation(reason,fresh,off)
    if not identity or not identity[0] or not math.isfinite(now_monotonic) or (after_monotonic is not None and not math.isfinite(after_monotonic)):
        return invalid("rest_identity_unavailable")
    raw,fresh=qualify_native_fields(live or {},fields=_FIELDS,now_monotonic=now_monotonic)
    if not fresh:
        return invalid("rest_native_data_invalid")
    off_code=raw["output_state_code_v2"]["value"]
    if off_code not in (0.,1.) or as_bool((live or {}).get("switch")) is not bool(off_code):
        return invalid("rest_output_disagreement",True)
    if off_code!=0.:
        return invalid("rest_output_on",True,False)
    v=raw["battery_voltage"]["value"]
    i=raw["current"]["value"]
    t=raw["temp_ext"]["value"]
    if v<=0 or i!=0.:
        return invalid("rest_voltage_or_current_unqualified",True,True)
    stamps=tuple(raw[k]["stamp"] for k in sorted(_FIELDS))
    source=tuple((raw[k]["device_id"],raw[k]["key"],raw[k]["generation"]) for k in sorted(_FIELDS))
    key=(*identity,source)
    same_source=(previous is not None and previous.identity[0]==identity[0]
                 and previous.identity[-1]==source)
    if same_source and any(a<=b for a,b in zip(stamps,previous.stamps)):
        return invalid("rest_callbacks_replayed",True,True)
    if interrupted or (after_monotonic is not None and min(stamps)<=after_monotonic):
        # Preserve high-water mark even for a rejected transition snapshot.
        return RelaxationCursor(key,stamps,raw["battery_voltage"]["stamp"],v,t,0,False),RelaxationObservation(
            "rest_transition_unqualified",True,True)
    stamp=raw["battery_voltage"]["stamp"]
    same=(previous is not None and previous.identity==key and previous.uninterrupted
          and all(0<a-b<=_MAX_GAP_S for a,b in zip(stamps,previous.stamps)))
    cursor=(RelaxationCursor(key,stamps,previous.first_stamp,previous.first_voltage_v,
                            previous.first_temperature_c,previous.count+1) if same
            else RelaxationCursor(key,stamps,stamp,v,t,1))
    return cursor,RelaxationObservation(
        "observed_off_segment" if same else "rest_first_observation",True,True,
        cursor.count,stamp-cursor.first_stamp,cursor.first_voltage_v,v,
        cursor.first_voltage_v-v,t-cursor.first_temperature_c)
