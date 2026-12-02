"""Read-only bounded range query and summaries for the agent.
Not an execution or hardware API. Legacy projections stay unqualified.
"""
import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from math import isfinite
from observation_core import summarize, trend
from rd_history import read_range, latest_segment, utc_string
from plateau import assess_current_plateau
from relaxation import analyze_rest
from rd_history import epoch_seconds

DEFAULT_DB="/opt/services/rd6018-bot/state/rd6018.db"

def query(path, *, start_utc, end_utc, epoch, max_rows=10000, max_gap_s=90,
          legacy_charge_scope=False, voltage_min=None, voltage_max=None,
          trend_window_s=3600, include_samples=False, after_id=0, plateau_slope=None, plateau_spread=None, rest_origin=None, rest_current_limit=None):
    if type(max_rows) is not int or not 1<=max_rows<=100000:
        raise ValueError("invalid maximum rows")
    if not isfinite(trend_window_s) or trend_window_s<=0:
        raise ValueError("invalid trend window")
    if (voltage_min is None)!=(voltage_max is None):
        raise ValueError("specify both voltage bounds")
    if voltage_min is not None and (not isfinite(voltage_min) or not isfinite(voltage_max) or voltage_min>=voltage_max):
        raise ValueError("invalid scope bounds")
    if (plateau_slope is None)!=(plateau_spread is None) or (plateau_slope is not None and not legacy_charge_scope):
        raise ValueError('plateau requires explicit charge scope, slope and spread')
    if (rest_origin is None)!=(rest_current_limit is None):
        raise ValueError('explicit rest origin and current limit required')
    if rest_origin is not None and (legacy_charge_scope or after_id or voltage_min is None or epoch_seconds(rest_origin)<epoch_seconds(start_utc)):
        raise ValueError('REST analysis requires complete non-charge range, voltage bounds and origin')
    if legacy_charge_scope and voltage_min is None:
        raise ValueError("legacy charge scope requires explicit voltage bounds")
    if type(after_id) is not int or after_id<0 or (after_id and legacy_charge_scope):
        raise ValueError('cursor only for ordinary range queries')
    rows=[]
    cursor=after_id
    invalid=0
    # Bound by scanned rows, not accepted rows.
    remaining=max_rows
    while remaining>0:
        page_size=min(5000,remaining)
        page,meta=read_range(path,start_utc=start_utc,end_utc=end_utc,epoch=epoch,
                             after_id=cursor,limit=page_size)
        rows.extend(page)
        invalid+=meta["invalid_timestamps"]
        if not meta["has_more"]:break
        if meta["next_after_id"]<=cursor:
            raise RuntimeError("cursor did not advance")
        cursor=meta["next_after_id"]
        remaining-=page_size
    if legacy_charge_scope and meta["has_more"]:
        raise ValueError("charge window truncated; increase max_rows or select an explicit shorter window")
    scoped=rows
    trailing=[]
    if legacy_charge_scope:
        def eligible(r):
            return r.voltage_v is not None and voltage_min<=r.voltage_v<=voltage_max and r.current_a is not None and r.current_a>=.05
        scoped,trailing=latest_segment(rows,max_gap_s=max_gap_s,eligible=eligible)
    result={"scope":"latest_contiguous_charge_segment" if legacy_charge_scope else "range",
            "source_quality":"legacy_projected","epoch":epoch,"start_utc":start_utc,"end_utc":end_utc,
            "rows_read":len(rows),"invalid_selected_timestamps":invalid,"truncated":meta["has_more"],
            "next_after_id":meta["next_after_id"],"summary":summarize(scoped,max_gap_s=max_gap_s,legacy_charge_scope=legacy_charge_scope),
            "latest":asdict(rows[-1]) if rows else None,"trailing_count":len(trailing),
            "first_after_segment":asdict(trailing[0]) if trailing else None}
    if scoped:
        window=[r for r in scoped if r.at>=scoped[-1].at-trend_window_s]
        result["trends"]={f:trend(window,f,max_gap_s=max_gap_s,min_span_s=trend_window_s*.9)
                          for f in ("voltage_v","current_a","temperature_c")}
    if plateau_slope is not None:
        result["plateau"]=assess_current_plateau(scoped if not trailing else [],window_s=trend_window_s,max_gap_s=max_gap_s,slope_limit_a_h=plateau_slope,spread_limit_a=plateau_spread)
    if rest_origin is not None:
        if meta["has_more"]:
            raise ValueError("rest window truncated")
        result["rest"]=analyze_rest(rows,origin_s=epoch_seconds(rest_origin),max_gap_s=max_gap_s,voltage_min=voltage_min,voltage_max=voltage_max,current_limit_a=rest_current_limit)
    if include_samples:result["samples"]=[asdict(r) for r in rows]
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default=DEFAULT_DB)
    p.add_argument("--start",required=True)
    p.add_argument("--end")
    p.add_argument("--epoch",required=True)
    p.add_argument("--after-id",type=int,default=0)
    p.add_argument("--max-rows",type=int,default=10000)
    p.add_argument("--max-gap",type=float,default=90)
    p.add_argument("--trend-window",type=float,default=3600)
    p.add_argument("--legacy-charge-scope",action="store_true")
    p.add_argument("--voltage-min",type=float)
    p.add_argument("--voltage-max",type=float)
    p.add_argument("--plateau-slope",type=float)
    p.add_argument("--plateau-spread",type=float)
    p.add_argument("--rest-origin")
    p.add_argument("--rest-current-limit",type=float)
    p.add_argument("--include-samples",action="store_true")
    a=p.parse_args()
    out=query(a.db,start_utc=a.start,end_utc=a.end or utc_string(datetime.now(timezone.utc).timestamp()),
              epoch=a.epoch,max_rows=a.max_rows,max_gap_s=a.max_gap,
              legacy_charge_scope=a.legacy_charge_scope,voltage_min=a.voltage_min,voltage_max=a.voltage_max,
              trend_window_s=a.trend_window,include_samples=a.include_samples,after_id=a.after_id,plateau_slope=a.plateau_slope,plateau_spread=a.plateau_spread,rest_origin=a.rest_origin,rest_current_limit=a.rest_current_limit)
    print(json.dumps(out,allow_nan=False,separators=(",",":")))

if __name__=="__main__":
    main()
