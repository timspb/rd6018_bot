"""Read-only observation primitives; no device imports, command paths or timers."""
from dataclasses import dataclass
from math import isfinite
from statistics import mean

def finite(value):
    return float(value) if type(value) in (int,float) and isfinite(value) else None

@dataclass(frozen=True)
class Sample:
    source: str
    epoch: str
    row_id: int
    at: float
    voltage_v: float | None
    current_a: float | None
    power_w: float | None
    temperature_c: float | None
    quality: str = "legacy_projected"

    def __post_init__(self):
        if not self.source or not self.epoch or type(self.row_id) is not int or self.row_id < 0 or finite(self.at) is None:
            raise ValueError("invalid sample identity/time")
        for field in ("voltage_v","current_a","power_w","temperature_c"):
            if getattr(self,field) is not None and finite(getattr(self,field)) is None:
                raise ValueError("nonfinite field")

def same_segment(a,b,max_gap_s):
    return (a.source == b.source and a.epoch == b.epoch
            and b.row_id > a.row_id and 0 < b.at-a.at <= max_gap_s)

def summarize(samples, *, max_gap_s, current_direction_qualified=False,
              legacy_charge_scope=False, min_current_a=0.05):
    """Integrate adjacent qualified samples only; no extrapolation across gaps.
    Legacy current magnitude can be integrated as observed charge ONLY with an
    explicitly supplied charge-only experiment scope. Never infer OFF from zero.
    Report source-side power, not battery-side energy.
    """
    if finite(max_gap_s) is None or max_gap_s <= 0 or finite(min_current_a) is None or min_current_a < 0:
        raise ValueError("invalid analysis limits")
    if type(current_direction_qualified) is not bool or type(legacy_charge_scope) is not bool:
        raise ValueError("explicit direction flags required")
    if current_direction_qualified and legacy_charge_scope:
        raise ValueError("choose one integration policy")
    rows=list(samples)
    if len({(s.source,s.epoch) for s in rows})>1:
        raise ValueError("summarize one source and epoch at a time")
    qin=qout=win=wout=0.0
    q_coverage=w_coverage=0.0
    gaps=invalid=excluded=0
    for a,b in zip(rows,rows[1:]):
        if not same_segment(a,b,max_gap_s):
            gaps+=1
            continue
        dt=b.at-a.at
        ia,ib=a.current_a,b.current_a
        if ia is None or ib is None:
            invalid+=1
            continue
        if legacy_charge_scope:
            if min(ia,ib)<min_current_a:
                excluded+=1
                continue
        elif not current_direction_qualified:
            excluded+=1
            continue
        # A sign change is a transition with unknown crossing; do not bridge it.
        if ia*ib<0:
            excluded+=1
            continue
        if ia==0 or ib==0:
            excluded+=1
            continue
        ah=(ia+ib)*dt/7200
        qin+=max(ah,0)
        qout+=max(-ah,0)
        q_coverage+=dt
        pa,pb=a.power_w,b.power_w
        if pa is not None and pb is not None and pa>=0 and pb>=0:
            wh=(pa+pb)*dt/7200
            if ah>0: win+=wh
            else: wout+=wh
            w_coverage+=dt
    def stats(field):
        v=[getattr(s,field) for s in rows if getattr(s,field) is not None]
        return dict(n=len(v),minimum=min(v),maximum=max(v),mean=mean(v)) if v else dict(n=0)
    return dict(samples=len(rows),first_at=rows[0].at if rows else None,last_at=rows[-1].at if rows else None,
                qin_ah=qin if q_coverage else None,qout_ah=qout if q_coverage and current_direction_qualified else None,
                source_win_wh=win if w_coverage else None,source_wout_wh=wout if w_coverage and current_direction_qualified else None,
                q_coverage_s=q_coverage,energy_coverage_s=w_coverage,gaps=gaps,invalid_pairs=invalid,excluded_pairs=excluded,
                direction_basis="qualified_signed" if current_direction_qualified else ("operator_declared_charge_scope" if legacy_charge_scope else "unknown"),
                voltage=stats("voltage_v"),current=stats("current_a"),temperature=stats("temperature_c"))

def trend(samples, field, *, max_gap_s, min_span_s, min_samples=3):
    """Least-squares slope over a contiguous same-source window, not CV proof."""
    if field not in ("voltage_v","current_a","temperature_c"):
        raise ValueError("unknown field")
    rows=list(samples)
    if len(rows)<min_samples or len(rows)<2 or any(not same_segment(a,b,max_gap_s) for a,b in zip(rows,rows[1:])):
        return None
    if rows[-1].at-rows[0].at<min_span_s:
        return None
    y=[getattr(s,field) for s in rows]
    if any(v is None for v in y): return None
    x=[(s.at-rows[0].at)/3600 for s in rows]
    mx,my=mean(x),mean(y)
    denom=sum((v-mx)**2 for v in x)
    if denom<=0: return None
    slope=sum((a-mx)*(b-my) for a,b in zip(x,y))/denom
    return dict(slope_per_hour=slope,span_s=rows[-1].at-rows[0].at,samples=len(rows),
                first=y[0],last=y[-1],residual_rms=(sum((b-my-slope*(a-mx))**2 for a,b in zip(x,y))/len(y))**.5)
