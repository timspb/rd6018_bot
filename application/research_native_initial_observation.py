"""Original physical pre-ON state for each independent D34 Native charge.

This is an immutable observation of the SAME ExecutionPort-owned START
readback and model-selected workpoint. It is not a second metrology source,
charger, recorder or additional permission to energize.
"""
from __future__ import annotations

from dataclasses import dataclass,asdict
from math import isfinite


@dataclass(frozen=True)
class NativeVisitInitialObservation:
    session_id:str
    battery_id:str
    stage_id:str
    visit:int
    observed_at_s:float
    battery_voltage_v:float
    measured_current_a:float
    battery_temp_c:float
    method_initial_voltage_v:float
    method_initial_current_a:float
    original_pre_on_off_verified:bool

    def to_document(self):
        return asdict(self)


def capture_original_native_initial(*,session_id,battery_id,stage_id,visit,
                                    observed_at_s,snapshot,requested_voltage_v,
                                    requested_current_a):
    from runtime.safety.output_policy import TelemetrySnapshot
    fields=(observed_at_s,requested_voltage_v,requested_current_a,
            getattr(snapshot,"battery_voltage_v",None),
            getattr(snapshot,"current_a",None),
            getattr(snapshot,"temp_ext_c",None))
    if (not isinstance(snapshot,TelemetrySnapshot)
            or snapshot.output_on is not False
            or any(type(x) not in (int,float) or not isfinite(x) for x in fields)
            or requested_voltage_v<=0 or requested_current_a<=0
            or not session_id or not battery_id or not stage_id
            or type(visit) is not int or visit<1):
        raise ValueError("original Native initial source lacks qualified pre-ON context")
    return NativeVisitInitialObservation(
        session_id,battery_id,stage_id,visit,
        float(observed_at_s),float(snapshot.battery_voltage_v),
        float(snapshot.current_a),float(snapshot.temp_ext_c),
        float(requested_voltage_v),float(requested_current_a),True)


__all__=["NativeVisitInitialObservation","capture_original_native_initial"]
