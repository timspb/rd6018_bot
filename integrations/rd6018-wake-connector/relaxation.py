"""Diagnostic voltage relaxation from an explicit operator OFF origin.
No recorder, no D063 replacement, no physical OFF or D18 qualification.
RD legacy projections retain their limitations.
"""
from observation_core import finite, same_segment, trend

DEFAULT_WINDOWS=((60,300),(300,900),(900,1800),(1800,3600))

def analyze_rest(samples, *, origin_s, max_gap_s, voltage_min, voltage_max,
                 current_limit_a, windows=DEFAULT_WINDOWS):
    for v in (origin_s,max_gap_s,voltage_min,voltage_max,current_limit_a):
        if finite(v) is None:raise ValueError("finite scope required")
    if origin_s<=0 or max_gap_s<=0 or not 0<voltage_min<voltage_max or current_limit_a<0:
        raise ValueError("invalid scope")
    for a,b in windows:
        if not 0<=a<b or b-a<2*max_gap_s:raise ValueError("invalid analysis window")
    rows=[r for r in samples if r.at>=origin_s]
    result={"basis":"operator_declared_off_legacy_projection","physical_off_qualified":False,
            "capacity_rest_qualified":False,"origin_s":origin_s,
            "status":"NO_DATA","windows":{},"sample_count":0}
    segment=[]
    for r in rows:
        if (not segment and r.at-origin_s>max_gap_s) or (segment and not same_segment(segment[-1],r,max_gap_s)):
            result.update(status="INTERRUPTED",reason="gap_or_epoch")
            break
        if r.voltage_v is None or not voltage_min<=r.voltage_v<=voltage_max:
            result.update(status="INTERRUPTED",reason="missing_or_out_of_scope_voltage")
            break
        if r.current_a is None or abs(r.current_a)>current_limit_a:
            result.update(status="INTERRUPTED",reason="current_not_within_declared_rest_scope")
            break
        segment.append(r)
    if segment:
        if result["status"]=="NO_DATA":result["status"]="OBSERVED"
        result.update(sample_count=len(segment),first_delay_s=segment[0].at-origin_s,
                      elapsed_s=segment[-1].at-origin_s,first_voltage_v=segment[0].voltage_v,
                      latest_voltage_v=segment[-1].voltage_v,
                      observed_drop_v=segment[0].voltage_v-segment[-1].voltage_v)
    for a,b in windows:
        w=[r for r in segment if origin_s+a<=r.at<=origin_s+b]
        key=f"{a:g}_{b:g}s"
        result["windows"][key]={"status":"INSUFFICIENT"}
        if len(w)<3 or w[0].at-origin_s-a>max_gap_s or origin_s+b-w[-1].at>max_gap_s:continue
        fit=trend(w,"voltage_v",max_gap_s=max_gap_s,min_span_s=b-a-2*max_gap_s)
        if fit is not None:
            result["windows"][key]={"status":"MEASURED_LEGACY","samples":len(w),
                "slope_mv_min":fit["slope_per_hour"]*1000/60,
                "observed_drop_mv":(w[0].voltage_v-w[-1].voltage_v)*1000,
                "first_elapsed_s":w[0].at-origin_s,"last_elapsed_s":w[-1].at-origin_s}
    return result
