"""Offline D13.2 morphology sensitivity; no hardware, no fault classifier."""
import csv, collections, math, hashlib
from datetime import datetime
import numpy as np
from d11_mit_kumar_pilot import DATA, FILES, FMT

def windows(t,v,i,*,w,step=10,band=5,nom=5.8,tol=.05,eps=.01):
    """Causal pair of finite-window slopes; uniform 1s research replay only.
    eps is a hypothetical absolute U bound, not calibrated instrument error."""
    t,v,i=map(np.asarray,(t,v,i))
    if not (len(t)==len(v)==len(i)) or len(t)<2*w+band:
        return np.empty((0,5))
    ends=np.arange(2*w+band-1,len(t),step)
    valid=np.isfinite(v)&np.isfinite(i)&(abs(i-nom)<=tol)
    bad=np.r_[0,np.cumsum(~valid)]
    gap=np.r_[0,np.cumsum(np.r_[False,np.diff(t)!=1])]
    start=ends-2*w-band+1
    good=(bad[ends+1]-bad[start]==0)&(gap[ends+1]-gap[start+1]==0)
    ends=ends[good]
    if not len(ends): return np.empty((0,5))
    offsets=np.arange(band)
    def med(e): return np.median(v[e[:,None]-offsets],axis=1)
    a,b,c=med(ends-2*w),med(ends-w),med(ends)
    prev=(a-b)*60/w; cur=(b-c)*60/w
    # Conservative bounded-error arithmetic: each voltage difference <=2eps,
    # curvature difference uses middle median twice, hence <=4eps.
    lower=cur-2*eps*60/w
    accel=cur-prev-4*eps*60/w
    return np.column_stack((ends,prev,cur,lower,accel))

def selftest():
    t=np.arange(1201); i=np.full(len(t),5.8)
    v=12.8-.0001*t
    a=windows(t,v,i,w=60); assert len(a) and np.all(a[:,4]<0)
    knee=v-np.maximum(t-700,0)*.002
    b=windows(t,knee,i,w=60); assert np.any((b[:,3]>.03)&(b[:,4]>0))
    dip=v-.18*np.exp(-((t-100)/40)**2)
    d=windows(t,dip,i,w=60); assert not np.any((d[:,0]>=300)&(d[:,3]>.03)&(d[:,4]>0))
    j=i.copy(); j[750]=0
    a=windows(t,knee,j,w=60); assert not any(e-124<=750<=e for e in a[:,0])
    tt=t.copy(); tt[750:]+=12
    a=windows(tt,knee,i,w=60); assert not any(e-124<750<=e for e in a[:,0])
    j=i.copy(); j[750]=6
    a=windows(t,knee,j,w=60); assert not any(e-124<=750<=e for e in a[:,0])
    j=knee.copy(); j[750]=np.nan
    a=windows(t,j,i,w=60); assert not any(e-124<=750<=e for e in a[:,0])
    assert not len(windows(t[:50],v[:50],i[:50],w=60))
    print("SYNTHETIC_PASS 8 checks; shape only",flush=True)

def read(path):
    block=[]; counts=collections.Counter(); first=True
    def finish():
        nonlocal first
        if first: first=False; counts["first"]+=1; return None
        a=np.asarray([r[:3] for r in block],float)
        ids=np.flatnonzero(abs(a[:,1]-5.8)<=.05)
        if not len(ids): counts["no_load"]+=1; return None
        k=int(ids[0]); v,i,q=a[k:].T
        if len(v)<3 or not np.all(np.isfinite(a[k:])) or not 10.4<=v[-1]<=10.52 or q[-1]<=0 or np.any(abs(i-5.8)>.05) or np.any(np.diff(q)<-.0002):
            counts["load_endpoint_counter"]+=1; return None
        if abs(q[-1]-q[0]-np.sum((i[:-1]+i[1:])*.5)/3600)>.03:
            counts["counter_integral"]+=1; return None
        t0=datetime.strptime(block[k][3],FMT)
        t=np.array([(datetime.strptime(r[3],FMT)-t0).total_seconds() for r in block[k:]])
        counts["selected"]+=1
        if np.all(np.diff(t)==1): counts["strict_contiguous"]+=1
        # reject reversed time entirely; duplicate and missing points invalidate local windows.
        if np.any(np.diff(t)<0): counts["reverse_clock"]+=1; return None
        return t,v,i,q
    with path.open(encoding="cp1252",newline="") as f:
        for r in csv.reader(f):
            if len(r)==7 and r[0]=="Discharge(CC)":
                block.append((float(r[1]),float(r[2]),float(r[4]),r[6]))
            elif block:
                a=finish(); block=[]
                if a is not None: yield a
        if block:
            a=finish()
            if a is not None: yield a
    print("ADMISSION",path.name,dict(counts),flush=True)

def run():
    selftest()
    for bid,name in FILES.items():
        p=DATA/name; print("SOURCE",bid,hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
        stats=collections.defaultdict(list); n=0
        for t,v,i,q in read(p):
            n+=1
            for w in (60,120):
                a=windows(t,v,i,w=w)
                for start in (0,300,600):
                    b=a[t[a[:,0].astype(int)]>=start]
                    for th in (.01,.03,.06):
                        key=(w,start,th)
                        row=None
                        if len(b):
                            hits=b[(b[:,3]>th)&(b[:,4]>0)]
                            if len(hits):
                                j=int(hits[0,0])
                                row=(float(q[-1]-q[j]),float(v[j]),float(t[j]),float(q[j]/q[-1]))
                            stats[key].append(row)
                        else: stats[key].append("NO_WINDOW")
        for key,rows in sorted(stats.items()):
            eligible=sum(r!="NO_WINDOW" for r in rows); hit=[r for r in rows if isinstance(r,tuple)]
            def desc(k):
                return [round(float(x),4) for x in np.percentile([r[k] for r in hit],[0,50,100])] if hit else []
            print("RESULT",bid,key,"total",n,"eligible",eligible,"hits",len(hit),"remaining_Ah",desc(0),"U",desc(1),"t_s",desc(2),"fraction",desc(3),flush=True)
if __name__=="__main__": run()
