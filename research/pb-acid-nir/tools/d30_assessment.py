"""D30 independent advisory findings; no START/STOP grants or charge thresholds."""
from dataclasses import dataclass,replace
from math import isfinite
from d30_observation import Sample,valid_interval
from d13_headroom_replay import headroom
from d13_discharge_replay import windows
from d18_service_contract import Measure,Gain,compare,retention,cycle,service,CycleFacts,ServiceFacts
from d13_discharge_policy_offline import finalize,Result

@dataclass(frozen=True)
class Shape:
    eta_s:float|None
    knee_candidate:bool|None
    raw_endpoint:bool|None

def discharge_shape(edges,*,target,tol,eps,cut,fast,slow,slope):
    # Exact D13 algorithms on qualified 1s CC observation only.
    # All thresholds explicit research inputs, not approved Pb settings.
    if not all(type(x) in (float,int) and isfinite(x) and x>=0 for x in (target,tol,eps,cut,slope)) or target<=0 or cut<=0 or type(fast) is not int or type(slow) is not int or min(fast,slow)<1:
        raise ValueError("reviewed analysis parameters")
    if not edges:return Shape(None,None,None)
    last=edges[-1].b
    raw=last.u<=cut if last.valid() and last.i<0 else None
    # Use only a contiguous, qualified suffix; no bridging a mode change.
    chain=[]
    for e in reversed(edges):
        if (not valid_interval(e,1) or e.b.t-e.a.t!=1
                or max(e.a.i,e.b.i)>=0
                or any(abs(-s.i-target)>tol for s in (e.a,e.b))
                or (chain and e.b!=chain[-1].a)):
            break
        chain.append(e)
    if not chain:return Shape(None,None,raw)
    points=[chain[-1].a]+[e.b for e in reversed(chain)]
    t=[s.t for s in points];v=[s.u for s in points];i=[-s.i for s in points]
    h=headroom(t,v,i,w=fast,eps=eps,nom=target,tol=tol,cut=cut)
    k=windows(t,v,i,w=slow,step=1,nom=target,tol=tol,eps=eps)
    eta=float(h[-1,2]) if len(h) and int(h[-1,0])==len(points)-1 else None
    knee=bool(k[-1,3]>slope and k[-1,4]>0) if len(k) and int(k[-1,0])==len(points)-1 else None
    return Shape(eta,knee,raw)

@dataclass(frozen=True)
class Capacity:
    battery:str
    revision:str
    protocol:str
    reference:str
    measure:Measure

def capacity(balance,decision,*,battery,revision,protocol,reference,error_ah,
             off_proven,post_stop_bounds,method_valid):
    result=finalize(decision,off_proven=off_proven,coverage_valid=balance.complete,
                    post_stop_bounds_proven=post_stop_bounds)
    if result is not Result.FULL or method_valid is not True or balance.qin!=0 or balance.qout<=0:return None
    if balance.identity[:2]!=(battery,revision):return None
    if not all(isinstance(x,str) and x for x in (battery,revision,protocol,reference)):return None
    return Capacity(battery,revision,protocol,reference,Measure(balance.qout,error_ah,protocol))

def matched(a,b,conditions_matched):
    return (isinstance(a,Capacity) and isinstance(b,Capacity) and conditions_matched is True
            and (a.battery,a.revision,a.protocol)==(b.battery,b.revision,b.protocol)
            and a.reference!=b.reference)

def compare_cycles(a,b,*,conditions_matched,min_gain,min_loss,facts):
    good=matched(a,b,conditions_matched)
    gain,bounds=compare(a.measure,b.measure,min_gain,min_loss) if good else (Gain.UNKNOWN,None)
    return gain,bounds,cycle(replace(facts,gain=gain,comparable=good and facts.comparable is True))

def retention_report(a,b,*,conditions_matched,storage_qualified,days):
    if not matched(a,b,conditions_matched) or storage_qualified is not True:return None
    return retention(a.measure,b.measure,days)

def service_advice(facts):
    return service(facts)
