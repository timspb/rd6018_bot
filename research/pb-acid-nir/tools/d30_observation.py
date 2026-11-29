"""D30 read-only battery-side measurement projection. No polling or actuation.
Independent interval qualification is supplied by existing observation owner.
Fixture qualification is not a metrological or physical proof.
"""
from dataclasses import dataclass
from math import isfinite
from d18_service_contract import integrate_segment,efficiency

@dataclass(frozen=True)
class Sample:
    battery:str
    revision:str
    session:str
    segment:str
    epoch:str
    source:str
    sequence:int
    t:float
    u:float
    i:float
    qualified:bool
    # i signed at battery: positive charge, negative discharge.
    # Source must qualify battery-side U/I, synchronism and direction.
    def valid(self):
        return (self.qualified is True and all(isinstance(x,str) and x for x in
            (self.battery,self.revision,self.session,self.segment,self.epoch,self.source))
            and type(self.sequence) is int and self.sequence>=0
            and all(type(x) in (int,float) and isfinite(x) for x in (self.t,self.u,self.i))
            and self.t>=0 and self.u>0)
    def key(self):
        return self.battery,self.revision,self.session,self.segment,self.epoch,self.source

@dataclass(frozen=True)
class Interval:
    a:Sample
    b:Sample
    qualified:bool

def valid_interval(edge,max_gap):
    a,b=edge.a,edge.b
    return (edge.qualified is True and a.valid() and b.valid() and a.key()==b.key()
            and b.sequence==a.sequence+1 and 0<b.t-a.t<=max_gap
            and a.i*b.i>=0) # no interpolation over direction transition

@dataclass(frozen=True)
class Balance:
    identity:tuple
    qin:float
    qout:float
    win:float
    wout:float
    covered_s:float
    missing_s:float
    complete:bool
    rejected:int
    def ratios(self,closed_state):
        return efficiency(self.qin,self.qout,self.win,self.wout,
                          closed_state=closed_state,coverage=self.complete)

def summarize(edges,*,identity,start,end,max_gap):
    if not all(type(x) in (float,int) and isfinite(x) for x in (start,end,max_gap)) or not 0<=start<end or max_gap<=0:
        raise ValueError("explicit observation extent")
    # One ordered canonical trace. Reject overlap/replay of interval time
    # globally, even across a different source/epoch.
    if type(identity) is not tuple or len(identity)!=3 or not all(isinstance(x,str) and x for x in identity):
        raise ValueError("complete battery/revision/session identity required")
    cursor=start; coverage=0.; totals=[0.]*4; rejected=0; missing=False
    high={}
    for e in edges:
        a,b=e.a,e.b
        if (not valid_interval(e,max_gap) or a.key()[:3]!=identity
                or a.t<cursor or b.t>end):
            rejected+=1;missing=True;continue
        stream=(a.source,a.epoch)
        prior=high.get(stream)
        if prior is not None and (a.sequence<prior.sequence or
              (a.sequence==prior.sequence and a!=prior)):
            rejected+=1;missing=True;continue
        if a.t!=cursor:missing=True
        q=integrate_segment(b.t-a.t,a.u,b.u,a.i,b.i)
        prospective=[x+y for x,y in zip(totals,q)]
        if not all(isfinite(x) and x>=0 for x in prospective):
            rejected+=1;missing=True;continue
        totals=prospective
        coverage+=b.t-a.t;cursor=b.t;high[stream]=b
    complete=not missing and cursor==end
    return Balance(identity,*totals,coverage,max(0.,end-start-coverage),complete,rejected)
