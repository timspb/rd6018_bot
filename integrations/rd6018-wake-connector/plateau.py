"""Experimental plateau assessment from two explicit contiguous windows.
A stable measured current is NOT proof of free CV, SOC or completion.
No automatic actuation or universal thresholds.
"""
from observation_core import finite, trend, same_segment

def assess_current_plateau(samples, *, window_s, max_gap_s, slope_limit_a_h, spread_limit_a):
    for value in (window_s,max_gap_s,slope_limit_a_h,spread_limit_a):
        if finite(value) is None or value<=0:
            raise ValueError("explicit positive plateau parameters required")
    if window_s < 4*max_gap_s:
        raise ValueError("window too short for allowed gap")
    rows=list(samples)
    result={"status":"INSUFFICIENT","current_only":True,
            "full_charge_qualified":False,"free_cv_qualified":False,
            "window_s":window_s,"slope_limit_a_h":slope_limit_a_h,
            "spread_limit_a":spread_limit_a}
    if not rows:return result
    end=rows[-1].at
    data=[s for s in rows if s.at>=end-2*window_s]
    if any(not same_segment(a,b,max_gap_s) for a,b in zip(data,data[1:])):
        result["status"]="DISCONTINUOUS"
        return result
    def check(left,right):
        w=[s for s in data if left<=s.at<=right]
        if len(w)<3 or w[0].at-left>max_gap_s or right-w[-1].at>max_gap_s:
            return None
        fit=trend(w,"current_a",max_gap_s=max_gap_s,min_span_s=window_s-2*max_gap_s)
        if fit is None:return None
        currents=[s.current_a for s in w]
        if min(currents)<=0:return None
        spread=max(currents)-min(currents)
        return {**fit,"spread_a":spread,"stable":abs(fit["slope_per_hour"])<=slope_limit_a_h and spread<=spread_limit_a}
    latest=check(end-window_s,end)
    preceding=check(end-2*window_s,end-window_s)
    result.update(latest=latest,preceding=preceding)
    if latest is None:return result
    if not latest["stable"]:result["status"]="TRENDING"
    elif preceding is not None and preceding["stable"]:result["status"]="PERSISTENT_CANDIDATE"
    else:result["status"]="CANDIDATE"
    return result
