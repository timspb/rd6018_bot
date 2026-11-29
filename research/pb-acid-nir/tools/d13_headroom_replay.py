"""D13.3 offline terminal-voltage headroom sensitivity. Never a hardware guard."""
import collections
import numpy as np
from d13_discharge_replay import read, DATA, FILES

def headroom(t,v,i,*,w,eps=.01,nom=5.8,tol=.05,cut=10.5):
    """At sample j: raw lower U, upper past secant decline, estimated seconds.
    Past secants do not bound future derivative. No smoothing of raw cutoff.
    Strict 1s windows only, no data bridge. Hypothetical error bound."""
    t,v,i=map(np.asarray,(t,v,i))
    if not (len(t)==len(v)==len(i)) or w<1 or len(t)<=w:
        return np.empty((0,3))
    ends=np.arange(w,len(t)); starts=ends-w
    valid=np.isfinite(t)&np.isfinite(v)&np.isfinite(i)&(abs(i-nom)<=tol)
    bad=np.r_[0,np.cumsum(~valid)]
    gap=np.r_[0,np.cumsum(np.r_[False,np.diff(t)!=1])]
    good=(bad[ends+1]-bad[starts]==0)&(gap[ends+1]-gap[starts+1]==0)
    j=ends[good]
    if not len(j): return np.empty((0,3))
    h=v[j]-eps-cut
    r=np.maximum(0,(v[j-w]-v[j]+2*eps)/w)
    eta=np.full(len(j),np.inf)
    np.divide(np.maximum(h,0),r,out=eta,where=r>0)
    eta[h<=0]=0
    return np.column_stack((j,r,eta))

def first_observed_endpoint(t,v,cut=10.5):
    ix=np.flatnonzero(np.isfinite(v)&(v<=cut))
    return int(ix[0]) if len(ix) else None

def first_warning(t,v,i,*,w,latency,eps=.01,cut=10.5):
    a=headroom(t,v,i,w=w,eps=eps,cut=cut)
    # Candidate uses only past data; no future endpoint information.
    hit=a[a[:,2]<=latency]
    return int(hit[0,0]) if len(hit) else None

def persistent_warning(t,ids,count=3):
    # Consecutive qualifying samples, not just N flags separated by a gap.
    ids=np.asarray(ids,dtype=int)
    streak=0; prev=None
    for j in ids:
        streak=streak+1 if prev is not None and j==prev+1 and t[j]-t[prev]==1 else 1
        if streak>=count: return int(j)
        prev=j
    return None

def classify(t,v,idx,latency,cut=10.5):
    end=first_observed_endpoint(t,v,cut)
    if end is None: return "NO_OBSERVED_ENDPOINT",None
    if idx is None: return "NO_WARNING",None
    if idx>=end: return "AT_OR_AFTER",float(t[end]-t[idx])
    lead=float(t[end]-t[idx])
    # Missing or duplicate timestamp anywhere between warning and first
    # observed crossing makes lead to actual crossing ambiguous.
    if not np.all(np.diff(t[idx:end+1])==1):
        return "GAP_TO_ENDPOINT",lead
    if lead>=latency+1: return "LEAD_GE_L_PLUS_1",lead
    return "LEAD_SHORT",lead

def selftest():
    t=np.arange(501); i=np.full(len(t),5.8); v=12-.004*t
    a=headroom(t,v,i,w=15,eps=0)
    assert np.allclose(a[:,1],.004)
    j=first_warning(t,v,i,w=15,latency=10,eps=0)
    assert j in (365,366)
    end=first_observed_endpoint(t,v); assert end==375
    assert classify(t,v,j,10)[0] in ("LEAD_SHORT","LEAD_GE_L_PLUS_1")
    gap=t.copy(); gap[100:]+=5
    a=headroom(gap,v,i,w=15)
    assert not any(e-15<100<=e for e in a[:,0])
    iv=i.copy(); iv[100]=0
    assert not any(e-15<=100<=e for e in headroom(t,v,iv,w=15)[:,0])
    nv=v.copy(); nv[100]=np.nan
    assert not any(e-15<=100<=e for e in headroom(t,nv,i,w=15)[:,0])
    # Unannounced abrupt collapse can defeat every causal predictor.
    flat=np.full(len(t),12.5); flat[300:]=10.3
    assert first_warning(t,flat,i,w=15,latency=10)==300
    assert classify(t,flat,300,10)[0]=="AT_OR_AFTER"
    # Contact/sensor step is observationally indistinguishable from cell step.
    step=np.full(len(t),12.0); step[300:]=10.51
    assert first_warning(t,step,i,w=15,latency=10)==300
    assert classify(t,step,300,10)[0]=="NO_OBSERVED_ENDPOINT"
    assert classify(t,flat,None,10)[0]=="NO_WARNING"
    assert classify(gap,v,90,10)[0]=="GAP_TO_ENDPOINT"
    assert persistent_warning(t,[1,2,3])==3
    assert persistent_warning(t,[1,2,4,5]) is None
    assert persistent_warning(gap,[98,99,100]) is None
    print("HEADROOM_SYNTHETIC_PASS 13 checks, includes unavoidable late detection",flush=True)

def run():
    selftest()
    for bid,name in FILES.items():
        totals=collections.defaultdict(collections.Counter)
        leads=collections.defaultdict(list)
        remaining=collections.defaultdict(list)
        n=0
        for t,v,i,q in read(DATA/name):
            n+=1
            end=first_observed_endpoint(t,v)
            for w in (5,15,60):
                a=headroom(t,v,i,w=w)
                for lat in (2,10,30):
                    key=(w,lat)
                    hits=a[a[:,2]<=lat]
                    j=int(hits[0,0]) if len(hits) else None
                    label,lead=classify(t,v,j,lat)
                    totals[key][label]+=1
                    if label in ("LEAD_GE_L_PLUS_1","LEAD_SHORT"):
                        leads[key].append(lead)
                        remaining[key].append(float(q[end]-q[j]))
            # Sensitivity only: fast persistence vs OR of fast/slow windows.
            a=headroom(t,v,i,w=5); b=headroom(t,v,i,w=15)
            for lat in (2,10,30):
                ai=a[a[:,2]<=lat,0].astype(int); bi=b[b[:,2]<=lat,0].astype(int)
                either=np.union1d(ai,bi)
                for variant,j in (("5s_3hits",persistent_warning(t,ai)),
                                  ("5or15",int(either[0]) if len(either) else None)):
                    key=(variant,lat); label,lead=classify(t,v,j,lat)
                    totals[key][label]+=1
                    if label in ("LEAD_GE_L_PLUS_1","LEAD_SHORT"):
                        leads[key].append(lead); remaining[key].append(float(q[end]-q[j]))
            # Comparator: direct raw U <= nominal cutoff + hypothetical eps.
            hit=np.flatnonzero(v<=10.51)
            j=int(hit[0]) if len(hit) else None
            for lat in (2,10,30):
                key=("raw",lat); label,lead=classify(t,v,j,lat)
                totals[key][label]+=1
                if label in ("LEAD_GE_L_PLUS_1","LEAD_SHORT"):
                    leads[key].append(lead); remaining[key].append(float(q[end]-q[j]))
        for k,c in totals.items():
            assert sum(c.values())==n
            def desc(x): return [round(float(a),4) for a in np.percentile(x,[0,50,100])] if x else []
            print("HEADROOM",bid,k,"N",n,dict(c),"lead_s",desc(leads[k]),"remaining_Ah",desc(remaining[k]),flush=True)
if __name__=="__main__": run()
