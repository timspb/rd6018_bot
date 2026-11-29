"""D13.4 pure reference semantics for a discharge attempt; no device access.
Fixture values are invented, not battery settings. Not an implementation owner.
"""
from dataclasses import dataclass, replace
from enum import Enum
from itertools import product
from math import isfinite

class Reason(str,Enum):
    SAFETY="SAFETY_STOP"
    DATA="DATA_INVALID"
    EARLY="EARLY_PROTECT_STOP"
    ENDPOINT="ENDPOINT_REACHED"
    COMPLETE="PROFILE_COMPLETE"
    LIMIT="LIMIT_STOP"
    INVALID="TEST_INVALID"
    CANCEL="CANCELLED"
    CONTINUE="CONTINUE"

class Result(str,Enum):
    PENDING="PENDING"
    CANDIDATE="FULL_PROTOCOL_CANDIDATE"
    FULL="FULL_PROTOCOL_RESULT"
    PARTIAL="PARTIAL"
    INVALID="INVALID"

@dataclass(frozen=True)
class Limits:
    wall_s:float
    active_s:float
    ah:float
    wh:float
    i_upper:float
    p_upper:float
    stop_latency_s:float
    def __post_init__(self):
        if any(type(x) not in (int,float) or not isfinite(x) or x<=0 for x in vars(self).values()):
            raise ValueError("finite positive independent bounds required")

@dataclass(frozen=True)
class Exposure:
    wall_s:float
    possibly_on_s:float
    # Upper dose uses independently enforced I/P bounds over all possible ON,
    # not trapezoid observed sums or assumed missing samples of zero.
    observed_ah:float
    observed_wh:float
    qualified:bool
    def valid(self):
        vals=(self.wall_s,self.possibly_on_s,self.observed_ah,self.observed_wh)
        return self.qualified is True and all(type(x) in (int,float) and isfinite(x) and x>=0 for x in vals) and self.possibly_on_s<=self.wall_s

@dataclass(frozen=True)
class Facts:
    mode:str="CAPACITY"
    unsafe:bool=False
    required_valid:bool=True
    early_protect:bool=False
    endpoint:bool=False
    dose_complete:bool=False
    # Complete method and temporal ordering established independently.
    protocol_valid:bool=True
    endpoint_before_limit:bool=False
    cancel:bool=False
    knee_candidate:bool=False
    restored:bool=False

@dataclass(frozen=True)
class Decision:
    reason:Reason
    result:Result
    request_off:bool

def budget_reached(l,e,*,reserve):
    t=e.possibly_on_s+reserve
    return (e.wall_s+reserve>=l.wall_s or t>=l.active_s
            or t*l.i_upper/3600>=l.ah or t*l.p_upper/3600>=l.wh)

def decide(l,e,f,latched=None):
    # Latch means no new ON. Subsequent unsafe facts still get independent
    # safety handling; original completion record is immutable.
    if latched is not None:
        if not latched.request_off: raise ValueError("only a stop can latch")
        return latched
    def stop(r,result=Result.PARTIAL): return Decision(r,result,True)
    if f.unsafe: return stop(Reason.SAFETY)
    if not e.valid() or f.required_valid is not True or f.restored:
        return stop(Reason.DATA,Result.INVALID)
    if e.observed_ah>e.possibly_on_s*l.i_upper/3600+1e-9 or e.observed_wh>e.possibly_on_s*l.p_upper/3600+1e-9:
        return stop(Reason.DATA,Result.INVALID)
    if f.early_protect: return stop(Reason.EARLY)
    if f.mode not in ("CAPACITY","PARTIAL","LOAD_TEST"): return stop(Reason.INVALID,Result.INVALID)
    if f.cancel: return stop(Reason.CANCEL)
    actual_limit=budget_reached(l,e,reserve=0)
    if f.endpoint:
        if f.mode=="CAPACITY":
            if not f.protocol_valid: return stop(Reason.INVALID,Result.INVALID)
            if actual_limit and not f.endpoint_before_limit: return stop(Reason.LIMIT)
            return stop(Reason.ENDPOINT,Result.CANDIDATE)
        return stop(Reason.ENDPOINT)
    if f.dose_complete and f.mode in ("PARTIAL","LOAD_TEST"):
        if not f.protocol_valid: return stop(Reason.INVALID,Result.INVALID)
        if actual_limit: return stop(Reason.LIMIT)
        return stop(Reason.COMPLETE)
    if budget_reached(l,e,reserve=l.stop_latency_s): return stop(Reason.LIMIT)
    if not f.protocol_valid: return stop(Reason.INVALID,Result.INVALID)
    # A knee by itself does not command OFF and cannot prove safety.
    return Decision(Reason.CONTINUE,Result.PENDING,False)

def finalize(decision,*,off_proven,coverage_valid,post_stop_bounds_proven):
    # A candidate endpoint is never a final successful report until all
    # required evidence, actual OFF, and exposure until OFF are established.
    if not decision.request_off or off_proven is not True: return Result.PENDING
    if coverage_valid is not True or post_stop_bounds_proven is not True:
        return Result.INVALID
    return Result.FULL if decision.result is Result.CANDIDATE else decision.result

def may_enable_next(*,terminal,off_proven,rd_off_proven,bw_off_proven,new_admission):
    # This is just an abstract predicate, not a readback qualification.
    return all(x is True for x in (terminal,off_proven,rd_off_proven,bw_off_proven,new_admission))

def selftest():
    l=Limits(3600,1800,3,40,6,80,10)
    e=Exposure(500,400,.5,6,True)
    f=Facts()
    assert decide(l,e,f).reason==Reason.CONTINUE
    assert decide(l,e,replace(f,knee_candidate=True)).reason==Reason.CONTINUE
    assert decide(l,e,replace(f,endpoint=True)).result==Result.CANDIDATE
    assert decide(l,e,replace(f,endpoint=True,protocol_valid=False)).result==Result.INVALID
    assert decide(l,e,replace(f,mode="PARTIAL",dose_complete=True)).reason==Reason.COMPLETE
    assert decide(l,e,replace(f,mode="LOAD_TEST",endpoint=True)).result==Result.PARTIAL
    assert decide(l,e,replace(f,dose_complete=True)).reason==Reason.CONTINUE
    assert decide(l,replace(e,wall_s=3591),f).reason==Reason.LIMIT
    assert decide(l,replace(e,wall_s=1800,possibly_on_s=1791),f).reason==Reason.LIMIT
    assert decide(l,replace(e,wall_s=1800,possibly_on_s=1800),replace(f,endpoint=True)).reason==Reason.LIMIT
    assert decide(l,replace(e,wall_s=1800,possibly_on_s=1800),replace(f,endpoint=True,endpoint_before_limit=True)).result==Result.CANDIDATE
    assert decide(l,replace(e,qualified=False),f).reason==Reason.DATA
    assert decide(l,replace(e,observed_ah=100),f).reason==Reason.DATA
    assert decide(l,replace(e,wall_s=float("nan")),f).reason==Reason.DATA
    assert decide(l,e,replace(f,restored=True)).reason==Reason.DATA
    stop=decide(l,e,replace(f,early_protect=True))
    assert decide(l,e,f,latched=stop)==stop
    for flags in product((False,True),repeat=5):
        assert may_enable_next(**dict(zip(("terminal","off_proven","rd_off_proven","bw_off_proven","new_admission"),flags)))==all(flags)
    assert decide(l,e,replace(f,mode="UNKNOWN")).reason==Reason.INVALID
    assert decide(l,e,replace(f,mode="PARTIAL",dose_complete=True,protocol_valid=False)).result==Result.INVALID
    full=decide(l,e,replace(f,endpoint=True))
    for flags in product((False,True),repeat=3):
        o,c,b=flags
        assert finalize(full,off_proven=o,coverage_valid=c,post_stop_bounds_proven=b)==(Result.PENDING if not o else Result.FULL if c and b else Result.INVALID)
    hits=set()
    for flags in product((False,True),repeat=8):
        unsafe,invalid,early,end,dose,protocol,cancel,limit=flags
        ex=replace(e,wall_s=3599) if limit else e
        a=Facts("PARTIAL",unsafe,not invalid,early,end,dose,protocol,False,cancel)
        r=decide(l,ex,a)
        hits.add(r.reason)
        if unsafe: assert r.reason==Reason.SAFETY
        elif invalid: assert r.reason==Reason.DATA
        elif early: assert r.reason==Reason.EARLY
        if r.reason!=Reason.CONTINUE: assert r.request_off
    assert hits==set(Reason)
    print("POLICY_PASS 18 focused assertions, 8 finalization combinations, 32 re-enable combinations, 256 priority combinations; all 9 reasons",flush=True)
if __name__=="__main__": selftest()
