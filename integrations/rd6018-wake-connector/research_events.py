"""Optional read-only research policy, independent of charger protection.
Pure event decisions. Never report physical OFF, SOC or completion from legacy I.
"""
from dataclasses import dataclass
from math import isfinite
from history_query import query
from rd_history import utc_string, epoch_seconds

@dataclass(frozen=True)
class ResearchScope:
    epoch: str
    start_utc: str
    voltage_min: float
    voltage_max: float
    window_s: float
    slope_limit: float
    spread_limit: float
    max_gap_s: float = 90
    max_age_s: float = 90

    @classmethod
    def parse(cls, raw):
        if type(raw) is not dict or set(raw)-set(cls.__dataclass_fields__):
            raise ValueError("invalid research scope")
        s=cls(**raw)
        if not isinstance(s.epoch,str) or not s.epoch or len(s.epoch)>64:
            raise ValueError("epoch required")
        epoch_seconds(s.start_utc)
        for f in ("voltage_min","voltage_max","window_s","slope_limit","spread_limit","max_gap_s","max_age_s"):
            v=getattr(s,f)
            if type(v) not in (int,float) or not isfinite(v) or v<=0:
                raise ValueError("invalid "+f)
        if s.voltage_min>=s.voltage_max or s.window_s<4*s.max_gap_s:
            raise ValueError("invalid scope bounds")
        return s

def observe(db, scope, now):
    return query(db,start_utc=scope.start_utc,end_utc=utc_string(now),
                 epoch=scope.epoch,legacy_charge_scope=True,
                 voltage_min=scope.voltage_min,voltage_max=scope.voltage_max,
                 trend_window_s=scope.window_s,max_gap_s=scope.max_gap_s,
                 plateau_slope=scope.slope_limit,plateau_spread=scope.spread_limit)

def project(scope, report, now):
    p={"research_epoch":scope.epoch,"research_state":"unknown"}
    if not isinstance(report,dict):return p
    if report.get("epoch")!=scope.epoch or report.get("truncated") is not False:
        return p
    latest=report.get("latest")
    if not isinstance(latest,dict):return p
    age=now-latest["at"]
    if not 0<=age<=scope.max_age_s:return p
    p["research_row_id"]=latest["row_id"]
    p["research_sample_at"]=latest["at"]
    s=report.get("summary",{})
    p["research_samples"]=s.get("samples",0)
    for k,out in (("qin_ah","research_qin_ah"),("source_win_wh","research_source_win_wh"),("q_coverage_s","research_coverage_s")):
        if s.get(k) is not None:p[out]=s[k]
    u,i=latest.get("voltage_v"),latest.get("current_a")
    if (type(u) not in (int,float) or not isfinite(u) or not scope.voltage_min<=u<=scope.voltage_max
            or type(i) not in (int,float) or not isfinite(i) or i<0):
        return p
    if i<.05:
        p["research_state"]="charge_not_observed"
        return p
    if report.get("trailing_count",0):return p
    if not s.get("samples"):return p
    p["research_state"]="charge_observed"
    t=report.get("trends",{}).get("current_a")
    if t:p["research_current_slope_a_h"]=t["slope_per_hour"]
    plateau=report.get("plateau",{}).get("status")
    if plateau:p["research_plateau"]=plateau
    return p

def transitions(previous, projection, *, max_gap_s=90):
    """State and events, stable identity by source epoch and first observed row.
    Initial discovery produces no transition; unknown breaks continuity.
    """
    prior=dict(previous or {})
    epoch=projection["research_epoch"]
    state=projection["research_state"]
    plateau=projection.get("research_plateau")
    events=[]
    row=projection.get("research_row_id")
    oldrow=prior.get("row")
    same=prior.get("epoch")==epoch and type(row) is int and type(oldrow) is int and row>oldrow
    if same:
        before_at=prior.get("sample_at")
        after_at=projection.get("research_sample_at")
        same=isinstance(before_at,(int,float)) and isinstance(after_at,(int,float)) and 0<after_at-before_at<=max_gap_s
    def event(kind):
        events.append((kind,f"{epoch}:{row}:{kind}",projection,"info"))
    if same:
        before=prior.get("state")
        if before=="charge_observed" and state=="charge_not_observed":
            event("research.charge_signal_ceased")
        if before=="charge_not_observed" and state=="charge_observed":
            event("research.charge_signal_resumed")
        if (before==state=="charge_observed" and plateau=="PERSISTENT_CANDIDATE"
                and prior.get("plateau")!="PERSISTENT_CANDIDATE"):
            event("research.plateau_candidate")
    if same or prior.get("epoch")!=epoch or state=="unknown" or (type(row) is int and (type(oldrow) is not int or row>oldrow)):
        return {"epoch":epoch,"row":row,"state":state,"plateau":plateau,"sample_at":projection.get("research_sample_at")},events
    # Same row is repeated poll, not a new measurement. Older row invalidates continuity.
    if type(row) is int and type(oldrow) is int and row<oldrow:
        return {"epoch":epoch,"row":row,"state":"unknown","plateau":None,"sample_at":projection.get("research_sample_at")},[]
    return prior,[]
