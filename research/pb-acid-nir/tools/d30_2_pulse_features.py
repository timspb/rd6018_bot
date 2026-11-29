"""Read-only active diagnostic features, not a controller or approved profile."""
from dataclasses import dataclass
from math import isfinite
from statistics import median
from d30_observation import Sample

@dataclass(frozen=True)
class Point:
    sample:Sample
    temp_c:float
    time_error_s:float

@dataclass(frozen=True)
class Window:
    # Time relative to independently bracketed actual electrical edge;
    # not host command issue or ACK.
    lo_s:float
    hi_s:float
    min_samples:int

@dataclass(frozen=True)
class Feature:
    time_window:tuple
    delta_u_v:float
    delta_i_a:float
    r_ohm:float
    interval_ohm:tuple

def valid_number(x):return type(x) in (int,float) and isfinite(x)

def response(before,after,*,edge_lo,edge_hi,base_window,window,max_gap_s,
             u_error_v,i_error_a,max_i_span_a,max_t_span_c,max_base_drift_v,
             transition_qualified,expected_direction):
    """Secant response between qualified steady-current windows.
    Interval is instrument-error + within-window spread only; not an
    electrochemical parameter confidence interval. No extrapolation to t=0.
    """
    if transition_qualified is not True or expected_direction not in (-1,1):return None
    values=(edge_lo,edge_hi,max_gap_s,u_error_v,i_error_a,max_i_span_a,max_t_span_c,max_base_drift_v)
    if not all(valid_number(x) for x in values) or edge_lo<0 or edge_hi<edge_lo or min(values[2:])<0 or max_gap_s==0:return None
    for w in (base_window,window):
        if not all(valid_number(x) for x in (w.lo_s,w.hi_s)) or w.hi_s<w.lo_s or type(w.min_samples) is not int or w.min_samples<2:return None
    if base_window.hi_s>=0 or window.lo_s<=0:return None
    if not before or not after:return None
    first=before[0].sample
    allp=tuple(before)+tuple(after)
    # Same battery/revision/session/epoch, same physical measurement channel;
    # segment may change only at independently qualified excitation edge.
    def key(s):return (s.battery,s.revision,s.session,s.epoch,s.source)
    if any(not p.sample.valid() or key(p.sample)!=key(first)
           or not valid_number(p.temp_c) or not valid_number(p.time_error_s)
           or p.time_error_s<0 for p in allp):return None
    if max(p.temp_c for p in allp)-min(p.temp_c for p in allp)>max_t_span_c:return None
    if any(a.sample.t>=b.sample.t or a.sample.sequence>=b.sample.sequence for a,b in zip(allp,allp[1:])):return None
    def collect(points,w):
        s=points[0].sample.segment
        if len(points)<w.min_samples or any(p.sample.segment!=s for p in points):return None
        for p in points:
            # Entire timestamp uncertainty interval must fit the desired
            # relative-time bin for every possible actual edge time.
            if p.sample.t-p.time_error_s-edge_hi<w.lo_s or p.sample.t+p.time_error_s-edge_lo>w.hi_s:return None
        if any(b.sample.sequence!=a.sample.sequence+1 or
               b.sample.t+b.time_error_s-a.sample.t+a.time_error_s>max_gap_s
               for a,b in zip(points,points[1:])):return None
        us=[p.sample.u for p in points];ii=[p.sample.i for p in points]
        if max(ii)-min(ii)>max_i_span_a:return None
        return us,ii
    a=collect(before,base_window);b=collect(after,window)
    if a is None or b is None:return None
    ua,ia=a;ub,ib=b
    if max(ua)-min(ua)>max_base_drift_v:return None
    du=median(ub)-median(ua);di=median(ib)-median(ia)
    # Normalize direction; for either sign, positive U/I slope expected.
    ul,uh=(min(ub)-max(ua)-2*u_error_v,max(ub)-min(ua)+2*u_error_v)
    il,ih=(min(ib)-max(ia)-2*i_error_a,max(ib)-min(ia)+2*i_error_a)
    if expected_direction<0:ul,uh=-uh,-ul;il,ih=-ih,-il
    if il<=0 or ul<=0:return None
    r=du/di
    bounds=(ul/ih,uh/il)
    if not all(isfinite(x) for x in (r,*bounds)):return None
    return Feature((window.lo_s,window.hi_s),du,di,r,bounds)

def required_delta_i(*,r_min_ohm,u_error_v,relative_u_error,allowed_span_v=0):
    """Necessary metrology condition only; never a command/setpoint.
    Worst-case two-reading U error + additional known spread over signal.
    Current/time/thermal errors still need separate treatment.
    """
    if not all(valid_number(x) for x in (r_min_ohm,u_error_v,relative_u_error,allowed_span_v)) or r_min_ohm<=0 or not 0<relative_u_error<1 or min(u_error_v,allowed_span_v)<0:raise ValueError("explicit metrology bounds")
    return (2*u_error_v+allowed_span_v)/(relative_u_error*r_min_ohm)
