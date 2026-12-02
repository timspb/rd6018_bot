"""D34 local pure research predicates over qualified owner observations.

No poller, storage, clock, actuator, D33 or Wake dependency. UNKNOWN never
authorizes a transition, even when other portions of an OR expression fail.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

FIELDS=frozenset({"voltage_v","current_a","temperature_c",
                  "charge_ah","charge_wh","discharge_ah","discharge_wh",
                  "sg_cell_1","sg_cell_2","sg_cell_3","sg_cell_4","sg_cell_5","sg_cell_6"})
OPS=frozenset({"gte","lte","slope_gte","slope_lte","span_lte"})
RESULTS=frozenset({"COMPLETED","GOAL_REACHED","LIMIT","DATA_INVALID",
                   "SAFETY_STOP","OPERATOR_STOP","REVIEW_REQUIRED"})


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
                                       "hold_s","max_gap_s","source"})
            or rule["field"] not in FIELDS or rule["op"] not in OPS):
        raise ValueError("unknown field/operation in research predicate")
    _num(rule["value"],"threshold")
    for key in ("window_s","hold_s","max_gap_s"):
        if key in rule:
            _num(rule[key],key,positive=True)
    trend=rule["op"].startswith("slope_") or rule["op"]=="span_lte"
    if trend and ("window_s" not in rule or "max_gap_s" not in rule):
        raise ValueError("trends need window and maximum sample gap")
    if "hold_s" in rule and ("max_gap_s" not in rule or trend):
        raise ValueError("continuous hold needs bounded gap and threshold comparator")
    if "source" in rule and rule["source"] not in ("native_rd","bw600","operator"):
        raise ValueError("invalid source")
    if "source" not in rule or "max_gap_s" not in rule:
        raise ValueError("qualified local source and freshness are required")
    if rule["field"] in ("voltage_v","current_a","temperature_c"):
        if rule["source"] not in ("native_rd","bw600"):
            raise ValueError("electrical measurements require physical source")
    if rule["field"].startswith("charge_") and rule["source"]!="native_rd":
        raise ValueError("charge dose needs qualified RD source")
    if rule["field"].startswith("sg_") and rule.get("source")!="operator":
        raise ValueError("specific gravity only from explicit operator observation")
    if rule["field"].startswith("discharge_") and rule.get("source")!="bw600":
        raise ValueError("discharge integrals require qualified BW source")


def _points(samples,rule,now):
    field=rule["field"]
    window=rule.get("window_s",rule.get("hold_s",0.))
    gap=rule.get("max_gap_s",0.)
    out=[]
    for item in samples:
        if type(item) is not dict or item.get("quality")!="qualified":
            continue
        if rule.get("source") is not None and item.get("source")!=rule["source"]:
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
            out.append((float(at),float(vals[field]),identity))
    return sorted(out)


def _calculate(rule,samples,now,results):
    if "all" in rule or "any" in rule:
        key="all" if "all" in rule else "any"
        sub=[_calculate(x,samples,now,results).matched for x in rule[key]]
        value=(False if False in sub else None if None in sub else True) if key=="all" else (
            True if True in sub else None if None in sub else False)
        return ConditionEvaluation(value,"compound_"+key)
    if "stage" in rule:
        status=results.get(rule["stage"])
        return ConditionEvaluation(
            None if status not in RESULTS else status==rule["status"],
            "stage_result" if status in RESULTS else "stage_result_unavailable")
    points=_points(samples,rule,now)
    if not points:
        return ConditionEvaluation(None,"qualified_data_missing")
    window=rule.get("window_s",rule.get("hold_s",0.))
    gap=rule.get("max_gap_s",0.)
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
    if op.startswith("slope_"):
        if len(points)<2 or points[-1][0]==points[0][0]:
            return ConditionEvaluation(None,"slope_needs_two_samples")
        value=(points[-1][1]-points[0][1])/(points[-1][0]-points[0][0])
    elif op=="span_lte":
        value=max(v for _,v,_ in points)-min(v for _,v,_ in points)
    if "hold_s" in rule:
        matched=all(v>=rule["value"] if op=="gte" else v<=rule["value"]
                    for _,v,_ in points)
    else:
        matched=value>=rule["value"] if op.endswith("gte") else value<=rule["value"]
    return ConditionEvaluation(matched,"qualified_predicate",value)


def evaluate_condition(rule: Mapping[str,Any], *,
                       samples, now_s:float, stage_results:Mapping[str,str]):
    validate_condition(rule)
    now=_num(now_s,"clock")
    if not isinstance(samples,(tuple,list)) or not isinstance(stage_results,Mapping):
        raise ValueError("typed observation history and stage outcomes required")
    return _calculate(rule,samples,now,stage_results)


__all__=["ConditionEvaluation","evaluate_condition","validate_condition","FIELDS","RESULTS"]
