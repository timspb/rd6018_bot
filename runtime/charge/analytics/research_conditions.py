"""D34 local pure research predicates over qualified owner observations.

No poller, storage, clock, actuator, D33 or Wake dependency. All numeric
derivatives are per second by default (or explicitly per hour). Window
samples from distinct original session/stage/visit/epoch cannot be combined.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

FIELDS=frozenset({
    "voltage_v","battery_voltage_v","output_voltage_v",
    "current_a","temperature_c","output_power_w",
    "set_voltage_v","set_current_a","is_cv","is_cc","regulation_code",
    "output_on","protection_code","rd_counter_ah","rd_counter_wh",
    "charge_ah","charge_wh","discharge_ah","discharge_wh",
    "sg_cell_1","sg_cell_2","sg_cell_3","sg_cell_4","sg_cell_5","sg_cell_6",
})
OPS=frozenset({"gte","lte","slope_gte","slope_lte","span_lte",
               "regression_gte","regression_lte"})
RESULTS=frozenset({
    "COMPLETED","GOAL_REACHED","PLANNED_DOSE","NO_EFFECT",
    "REPEATS_EXHAUSTED","LIMIT","DATA_INVALID","SAFETY_STOP",
    "OPERATOR_STOP","REVIEW_REQUIRED",
})
_RATE_OPS=frozenset({"slope_gte","slope_lte","regression_gte","regression_lte"})


@dataclass(frozen=True)
class ConditionEvaluation:
    matched: bool | None
    reason: str
    observed: float | None = None

    @property
    def status(self):
        return "UNKNOWN" if self.matched is None else (
            "MATCH" if self.matched else "NO_MATCH")


def _num(v,label,positive=False):
    if type(v) not in (int,float) or not isfinite(v) or positive and v<=0:
        raise ValueError(f"{label}: finite {'positive ' if positive else ''}number required")
    return float(v)


def validate_condition(rule,*,depth=0,budget=None):
    if budget is None:
        budget=[0]
    budget[0]+=1
    if budget[0]>64 or depth>6 or type(rule) is not dict:
        raise ValueError("unbounded/invalid research predicate")
    if set(rule) in ({"all"},{"any"}):
        nodes=rule[next(iter(rule))]
        if type(nodes) is not list or not 1<=len(nodes)<=12:
            raise ValueError("compound predicate requires bounded children")
        for child in nodes:
            validate_condition(child,depth=depth+1,budget=budget)
        return
    if set(rule)=={"stage","status"}:
        if type(rule["stage"]) is not str or not rule["stage"] or rule["status"] not in RESULTS:
            raise ValueError("invalid prior stage condition")
        return
    if (not {"field","op","value"}.issubset(rule)
            or not set(rule).issubset({"field","op","value","window_s",
                                       "hold_s","max_gap_s","source",
                                       "rate_unit"})
            or rule["field"] not in FIELDS or rule["op"] not in OPS):
        raise ValueError("unknown field/operation in research predicate")
    _num(rule["value"],"threshold")
    for key in ("window_s","hold_s","max_gap_s"):
        if key in rule:
            _num(rule[key],key,positive=True)
    trend=rule["op"] in _RATE_OPS or rule["op"]=="span_lte"
    if trend and ("window_s" not in rule or "max_gap_s" not in rule):
        raise ValueError("trends need window and maximum sample gap")
    if "hold_s" in rule and ("max_gap_s" not in rule or trend):
        raise ValueError("continuous hold needs bounded gap and threshold comparator")
    if "rate_unit" in rule:
        if rule["op"] not in _RATE_OPS or rule["rate_unit"] not in ("per_s","per_h"):
            raise ValueError("rate_unit requires derivative per_s or per_h")
    if rule.get("source") not in ("native_rd","bw600","operator") or "max_gap_s" not in rule:
        raise ValueError("qualified local source and freshness are required")
    if rule["field"] in (
            "voltage_v","battery_voltage_v","output_voltage_v","current_a",
            "temperature_c","output_power_w","set_voltage_v","set_current_a",
            "is_cv","is_cc","regulation_code","output_on","protection_code",
            "rd_counter_ah","rd_counter_wh"):
        if (rule["source"] not in ("native_rd","bw600")
                or (rule["field"] in (
                    "battery_voltage_v","output_voltage_v","output_power_w",
                    "set_voltage_v","set_current_a","is_cv","is_cc",
                    "regulation_code","output_on","protection_code",
                    "rd_counter_ah","rd_counter_wh")
                    and rule["source"]!="native_rd")):
            raise ValueError("field cannot originate from requested source")
    if rule["field"].startswith("charge_") and rule["source"]!="native_rd":
        raise ValueError("charge dose needs qualified RD source")
    if rule["field"].startswith("discharge_") and rule["source"]!="bw600":
        raise ValueError("discharge integrals require qualified BW source")
    if rule["field"].startswith("sg_") and rule["source"]!="operator":
        raise ValueError("specific gravity only from explicit operator observation")


def _points(samples,rule,now,scope):
    field=rule["field"]
    window=rule.get("window_s",rule.get("hold_s",0.))
    gap=rule["max_gap_s"]
    out=[]
    for item in samples:
        if type(item) is not dict or item.get("quality")!="qualified":
            continue
        if item.get("source")!=rule["source"]:
            continue
        if scope is not None and any(item.get(k)!=scope[k] for k in (
                "session","stage","visit")):
            continue
        at=item.get("timestamp_s")
        vals=item.get("values")
        if (type(at) not in (int,float) or not isfinite(at)
                or not isinstance(vals,Mapping)
                or type(vals.get(field)) not in (int,float)
                or not isfinite(vals[field])):
            continue
        if now-window-gap<=at<=now:
            identity=item.get("source_epoch") or item.get("source_reference")
            if scope is not None and (type(identity) is not str or not identity):
                continue
            out.append((float(at),float(vals[field]),identity))
    return sorted(out)


def _calculate(rule,samples,now,results,scope):
    if "all" in rule or "any" in rule:
        key="all" if "all" in rule else "any"
        sub=[_calculate(x,samples,now,results,scope).matched for x in rule[key]]
        value=(False if False in sub else None if None in sub else True) if key=="all" else (
            True if True in sub else None if None in sub else False)
        return ConditionEvaluation(value,"compound_"+key)
    if "stage" in rule:
        status=results.get(rule["stage"])
        return ConditionEvaluation(
            None if status not in RESULTS else status==rule["status"],
            "stage_result" if status in RESULTS else "stage_result_unavailable")
    points=_points(samples,rule,now,scope)
    if not points:
        return ConditionEvaluation(None,"qualified_data_missing")
    window=rule.get("window_s",rule.get("hold_s",0.))
    gap=rule["max_gap_s"]
    if window:
        if (any(not isinstance(point[2],str) or not point[2].strip()
                for point in points)
                or len({point[2] for point in points})!=1):
            return ConditionEvaluation(None,"source_epoch_unqualified")
        if (points[0][0]>now-window or points[-1][0]<now-gap
                or any(b[0]-a[0]>gap for a,b in zip(points,points[1:]))):
            return ConditionEvaluation(None,"history_window_gap")
    elif points[-1][0]<now-gap:
        return ConditionEvaluation(None,"sample_stale")
    op=rule["op"]
    value=points[-1][1]
    if op in _RATE_OPS:
        if len(points)<2 or points[-1][0]==points[0][0]:
            return ConditionEvaluation(None,"trend_needs_two_samples")
        if op.startswith("slope_"):
            value=(points[-1][1]-points[0][1])/(points[-1][0]-points[0][0])
        else:
            # Ordinary least squares on the existing locally qualified
            # sample window. No chemistry-specific smoothing defaults.
            n=len(points)
            origin=points[0][0]
            x=[p[0]-origin for p in points]
            y=[p[1] for p in points]
            mx=sum(x)/n
            my=sum(y)/n
            denom=sum((t-mx)**2 for t in x)
            if denom<=0:
                return ConditionEvaluation(None,"trend_timestamp_variance_missing")
            value=sum((t-mx)*(z-my) for t,z in zip(x,y))/denom
        if rule.get("rate_unit","per_s")=="per_h":
            value*=3600
    elif op=="span_lte":
        value=max(v for _,v,_ in points)-min(v for _,v,_ in points)
    if "hold_s" in rule:
        matched=all(v>=rule["value"] if op=="gte" else v<=rule["value"]
                    for _,v,_ in points)
    else:
        matched=value>=rule["value"] if op.endswith("gte") else value<=rule["value"]
    return ConditionEvaluation(matched,"qualified_predicate",value)


def evaluate_condition(rule: Mapping[str,Any], *,
                       samples, now_s:float, stage_results:Mapping[str,str],
                       scope:Mapping[str,Any]|None=None):
    validate_condition(rule)
    now=_num(now_s,"clock")
    if not isinstance(samples,(tuple,list)) or not isinstance(stage_results,Mapping):
        raise ValueError("typed observation history and stage outcomes required")
    if scope is not None and (
            not isinstance(scope,Mapping)
            or set(scope)!={"session","stage","visit"}
            or any(type(scope[k]) is not str or not scope[k]
                   for k in ("session","stage"))
            or type(scope["visit"]) is not int or scope["visit"]<1):
        raise ValueError("exact qualified session/stage/visit scope required")
    return _calculate(rule,samples,now,stage_results,scope)


__all__=["ConditionEvaluation","evaluate_condition","validate_condition","FIELDS","RESULTS"]
