"""Offline D13.6-D18 reference decisions and arithmetic; not runtime or safety approval."""
from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite, isclose
from itertools import product

class Gain(str,Enum):
    UNKNOWN="UNKNOWN"
    IMPROVED="IMPROVED"
    WORSE="WORSE"
    EQUIVALENT="EQUIVALENT"

@dataclass(frozen=True)
class Measure:
    q:float
    error:float
    protocol:str
    valid:bool=True
    def __post_init__(self):
        if not all(type(x) in (float,int) and isfinite(x) and x>=0 for x in (self.q,self.error)):
            raise ValueError("nonnegative finite value and bound required")
        if not isinstance(self.protocol,str) or not self.protocol.strip():
            raise ValueError("matched conditions required")
    def matches(self,other):
        # Caller must establish actual matching conditions, not merely equal labels.
        return self.valid is True and other.valid is True and self.protocol==other.protocol

def compare(a,b,min_gain,min_loss):
    if not all(type(x) in (int,float) and isfinite(x) and x>=0 for x in (min_gain,min_loss)):
        raise ValueError("nonnegative finite significance bands required")
    if not a.matches(b): return Gain.UNKNOWN,None
    d=b.q-a.q; e=a.error+b.error
    lo,hi=d-e,d+e
    if lo>min_gain: g=Gain.IMPROVED
    elif hi< -min_loss: g=Gain.WORSE
    elif lo>=-min_loss and hi<=min_gain: g=Gain.EQUIVALENT
    else: g=Gain.UNKNOWN
    return g,(lo,hi)

def retention(a,b,days):
    if not a.matches(b) or a.q<=a.error or type(days) not in (int,float) or not isfinite(days) or days<=0:
        return None
    return {"loss_ah":a.q-b.q,
            "loss_bounds":(a.q-b.q-a.error-b.error,a.q-b.q+a.error+b.error),
            "retained_fraction":b.q/a.q,
            "fraction_bounds":(max(0,b.q-b.error)/(a.q+a.error),(b.q+b.error)/(a.q-a.error)),
            "apparent_ah_per_day":(a.q-b.q)/days}

def efficiency(qin,qout,win,wout,*,closed_state,coverage):
    if closed_state is not True or coverage is not True: return None
    if not all(type(x) in (int,float) and isfinite(x) and x>=0 for x in (qin,qout,win,wout)):
        return None
    if min(qin,win)<=0: return None
    return qout/qin,wout/win,(qin/qout if qout>0 else None)

def integrate_segment(t,u0,u1,i0,i1):
    """Exact integral of linear U and I on one independently qualified interval.
    Not permission to integrate across a physical charge/load transition."""
    if not all(type(x) in (int,float) and isfinite(x) for x in (t,u0,u1,i0,i1)) or t<=0 or min(u0,u1)<0:
        raise ValueError("invalid qualified interval")
    bounds=[0.,1.]
    if i0*i1<0: bounds.insert(1,-i0/(i1-i0))
    Qin=Qout=Win=Wout=0.
    for x,y in zip(bounds,bounds[1:]):
        a,b=u0+(u1-u0)*x,u0+(u1-u0)*y
        c,d=i0+(i1-i0)*x,i0+(i1-i0)*y
        h=t*(y-x)/3600
        q=h*(c+d)/2
        e=h*(2*a*c+a*d+b*c+2*b*d)/6
        if q>=0: Qin+=q; Win+=e
        else: Qout-=q; Wout-=e
    return Qin,Qout,Win,Wout

class Cycle(str,Enum):
    SAFETY="STOP_SAFETY"
    DIAGNOSTIC="STOP_DIAGNOSTIC"
    LIMIT="STOP_LIMIT"
    USE="COMPLETE_USE"
    REVIEW="REVIEW"
    STOP="STOP_METHOD"
    NEXT="NEXT_REVIEWED_CYCLE"

@dataclass(frozen=True)
class CycleFacts:
    unsafe:bool=False
    valid:bool=True
    off_proven:bool=True
    budget_next:bool=True
    function:str="UNKNOWN"
    gain:Gain=Gain.UNKNOWN
    next_basis:bool=False
    comparable:bool=True

def cycle(f):
    if f.unsafe is True: return Cycle.SAFETY
    if f.unsafe is not False or f.valid is not True or f.off_proven is not True: return Cycle.DIAGNOSTIC
    if f.budget_next is not True: return Cycle.LIMIT
    if f.function=="ADEQUATE": return Cycle.USE
    if f.function!="INSUFFICIENT" or f.comparable is not True: return Cycle.REVIEW
    if f.gain in (Gain.WORSE,Gain.EQUIVALENT): return Cycle.STOP
    if f.gain is Gain.IMPROVED and f.next_basis is True: return Cycle.NEXT
    return Cycle.REVIEW if f.gain is Gain.UNKNOWN else Cycle.STOP

class Service(str,Enum):
    SAFETY="STOP_SAFETY"
    REVIEW="REVIEW"
    USE="USE_MONITOR"
    NORMAL="NORMAL"
    DIAG="DIAGNOSTIC"
    RECOVERY="RECOVERY_CANDIDATE"
    RETENTION="RETENTION_MONITOR"

@dataclass(frozen=True)
class ServiceFacts:
    unsafe:bool=False
    mandatory_valid:bool=True
    function:str="UNKNOWN"
    need_charge:bool|None=None
    normal_admitted:bool=False
    ordinary_prepared:bool=False
    confirmed_loss_history:bool=False
    diagnostic_needed:bool=False
    diagnostic_admitted:bool=False
    recovery_basis:bool=False
    budget:bool=False
    retention_goal:bool=False

def service(f):
    if f.unsafe is True: return Service.SAFETY
    if f.unsafe is not False or f.mandatory_valid is not True: return Service.REVIEW
    if f.function not in ("ADEQUATE","INSUFFICIENT","UNKNOWN"): return Service.REVIEW
    if f.need_charge is True:
        return Service.NORMAL if f.normal_admitted is True else Service.REVIEW
    if f.function=="ADEQUATE" and f.need_charge is False:
        return Service.RETENTION if f.retention_goal is True else Service.USE
    if f.function=="UNKNOWN":
        if f.diagnostic_needed is True and f.diagnostic_admitted is True: return Service.DIAG
        return Service.RETENTION if f.retention_goal is True else Service.REVIEW
    if f.function=="INSUFFICIENT":
        if f.ordinary_prepared is not True and f.confirmed_loss_history is not True:
            return Service.NORMAL if f.normal_admitted is True else Service.REVIEW
        if f.need_charge is False and f.recovery_basis is True and f.budget is True:
            return Service.RECOVERY
    return Service.REVIEW

def adapt(*,mode,unsafe,valid,off_latched,basis,bounded,next_target,current_target):
    if unsafe is not False or valid is not True or off_latched is not False: return "OFF"
    if mode not in ("CAPACITY","PARTIAL","LOAD_TEST","CP","CR"): return "REVIEW"
    if next_target==current_target: return "KEEP"
    if mode=="CAPACITY": return "OFF_INVALID_REFERENCE"
    if basis is True and bounded is True: return "REVIEWED_STEP"
    return "REVIEW"

def selftest():
    a=Measure(40,1,"matched"); b=Measure(44,1,"matched")
    assert compare(a,b,1,1)==(Gain.IMPROVED,(2,6))
    assert compare(b,Measure(44.5,1,"matched"),1,1)==(Gain.UNKNOWN,(-1.5,2.5))
    assert compare(b,a,1,1)[0] is Gain.WORSE
    assert compare(Measure(44,.1,"matched"),Measure(44.1,.1,"matched"),1,1)[0] is Gain.EQUIVALENT
    assert compare(a,replace(b,protocol="other"),1,1)==(Gain.UNKNOWN,None)
    assert compare(a,replace(b,valid=False),1,1)==(Gain.UNKNOWN,None)
    r=retention(Measure(60,1,"matched"),Measure(57,1,"matched"),30)
    assert r["loss_bounds"]==(1,5) and isclose(r["apparent_ah_per_day"],.1)
    assert retention(Measure(1,1,"matched"),b,30) is None
    assert retention(a,b,0) is None
    assert retention(a,b,30)["loss_ah"]<0
    eta=efficiency(50,45,700,540,closed_state=True,coverage=True)
    assert isclose(eta[0],.9) and isclose(eta[1],540/700)
    assert efficiency(50,45,700,540,closed_state=False,coverage=True) is None
    assert efficiency(50,55,700,540,closed_state=True,coverage=True)[0]>1
    assert efficiency(0,0,0,0,closed_state=True,coverage=True) is None
    assert integrate_segment(3600,12,12,2,2)==(2,0,24,0)
    assert integrate_segment(3600,12,12,-2,-2)==(0,2,0,24)
    assert integrate_segment(3600,12,12,-2,2)==(.5,.5,6,6)
    q=integrate_segment(3600,10,14,1,3)
    assert q[:2]==(2,0) and isclose(q[2],74/3)
    for mode in ("CAPACITY","PARTIAL","LOAD_TEST","CP","CR"):
        for safe,valid,latch,basis,bounded in product((False,True),repeat=5):
            d=adapt(mode=mode,unsafe=not safe,valid=valid,off_latched=latch,basis=basis,bounded=bounded,next_target=2,current_target=3)
            if not safe or not valid or latch: assert d=="OFF"
            elif mode=="CAPACITY": assert d=="OFF_INVALID_REFERENCE"
            elif basis and bounded: assert d=="REVIEWED_STEP"
            else: assert d=="REVIEW"
    n=0; ch=set()
    for unsafe,valid,off,budget,basis,matched in product((False,True),repeat=6):
        for function,gain in product(("UNKNOWN","ADEQUATE","INSUFFICIENT"),Gain):
            f=CycleFacts(unsafe,valid,off,budget,function,gain,basis,matched)
            d=cycle(f); ch.add(d); n+=1
            if unsafe: assert d is Cycle.SAFETY
            elif not valid or not off: assert d is Cycle.DIAGNOSTIC
            elif not budget: assert d is Cycle.LIMIT
            elif function=="ADEQUATE": assert d is Cycle.USE
            if d is Cycle.NEXT: assert function=="INSUFFICIENT" and gain is Gain.IMPROVED and basis and matched and budget and valid and off and not unsafe
    assert ch==set(Cycle)
    m=0; sh=set()
    for flags in product((False,True),repeat=10):
        unsafe,valid,normal,prepared,history,needed,diag,basis,budget,retain=flags
        for function,need in product(("UNKNOWN","ADEQUATE","INSUFFICIENT"),(None,False,True)):
            f=ServiceFacts(unsafe,valid,function,need,normal,prepared,history,needed,diag,basis,budget,retain)
            d=service(f); sh.add(d); m+=1
            if unsafe: assert d is Service.SAFETY
            elif not valid: assert d is Service.REVIEW
            if d is Service.RECOVERY:
                assert function=="INSUFFICIENT" and need is False and (prepared or history) and basis and budget and valid and not unsafe
            if d is Service.NORMAL: assert normal and valid and not unsafe
            if d is Service.DIAG: assert needed and diag and valid and not unsafe and function=="UNKNOWN"
    assert sh==set(Service)
    assert service(ServiceFacts(function="ADEQUATE",need_charge=False)) is Service.USE
    assert service(ServiceFacts(function="ADEQUATE",need_charge=None)) is Service.REVIEW
    assert service(ServiceFacts(unsafe=None)) is Service.REVIEW
    assert cycle(CycleFacts(unsafe=None)) is Cycle.DIAGNOSTIC
    print("D18_PASS",n,"cycle,",m,"service, 160 adaptive combinations, 22 focused arithmetic/unknown checks",flush=True)
if __name__=="__main__": selftest()
