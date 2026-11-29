"""D11: inspect MIT control log timing and charge preparation; no hardware."""
import csv, collections, statistics, json
from pathlib import Path
from datetime import datetime
import numpy as np
from d11_mit_kumar_pilot import DATA, FILES, FMT

W=(10,60,300)
def ts(s): return datetime.strptime(s,FMT)
def read(path):
    block=[]; last_charge=None; preceding=None; results=[]; rejects=collections.Counter()
    def finish():
        if not block: return
        if preceding is None: rejects['no_previous_charge']+=1; return
        a=np.asarray([r[:3] for r in block],float)
        ids=np.flatnonzero(abs(a[:,1]-5.8)<=.05)
        if not len(ids): rejects['no_load']+=1; return
        i=int(ids[0]); v,cur,q=a[i:].T
        if len(v)<2 or not (10.4<=v[-1]<=10.52 and q[-1]>0) or np.any(abs(cur-5.8)>.05) or np.any(np.diff(q)<-.0002):
            rejects['load_or_endpoint']+=1; return
        nom=float(np.sum((cur[:-1]+cur[1:])*.5)/3600)
        if abs(q[-1]-q[0]-nom)>.03: rejects['counter']+=1; return
        t0=ts(block[i][3])
        t=np.array([(ts(r[3])-t0).total_seconds() for r in block[i:]])
        dt=np.diff(t)
        qc=float(np.sum((cur[:-1]+cur[1:])*.5*dt)/3600)
        rec={'q':float(q[-1]),'gap':float(t[-1]-(len(t)-1)),
             'q_delta_clock':qc-float(q[-1]-q[0]),'dt0':int(np.sum(dt==0)),
             'dtnegative':int(np.sum(dt<0)),'dtbig':int(np.sum(dt>1)),
             'maxdt':float(max(dt)),'charge_v':preceding[0],'charge_i':preceding[1],
             'charge_to_load_s':(t0-ts(preceding[2])).total_seconds()}
        for w in W:
            target=5.8*w/3600
            if q[-1]-q[0]>=target: rec['counter'+str(w)]=float(np.interp(target,q-q[0],v))
            if min(dt)<0 or t[-1]<w: continue
            j=int(np.searchsorted(t,w,side='left'))
            if j>0 and t[j]-t[j-1]<=2:
                rec['clock'+str(w)]=float(np.interp(w,t,v))
        results.append(rec)
    with path.open(encoding='cp1252',newline='') as f:
        for r in csv.reader(f):
            if len(r)==7 and r[0]=='Discharge(CC)':
                if not block: preceding=last_charge
                block.append((float(r[1]),float(r[2]),float(r[4]),r[6]))
            else:
                if block: finish(); block=[]; last_charge=None
                if len(r)==6 and r[0]=='Charge':
                    last_charge=(float(r[1]),float(r[2]),r[5])
        if block: finish()
    return results,rejects
def describe(a): return [round(float(np.min(a)),5),round(float(np.median(a)),5),round(float(np.max(a)),5)]
def run():
    groups={}
    for bid,name in FILES.items():
        g,r=read(DATA/name); groups[bid]=g
        print('GROUP',bid,'n',len(g),'reject',dict(r),'gap_min_med_max',describe([x['gap'] for x in g]),'clock_Ah_error',describe([x['q_delta_clock'] for x in g]),'dt_zero',sum(x['dt0'] for x in g),'dt_negative',sum(x['dtnegative'] for x in g),'dt_gt1',sum(x['dtbig'] for x in g),'max_dt',max(x['maxdt'] for x in g),'charge_end_V',describe([x['charge_v'] for x in g]),'charge_end_I',describe([x['charge_i'] for x in g]),'charge_to_load_s',describe([x['charge_to_load_s'] for x in g]),'charge_I_le_0.35',sum(x['charge_i']<=.35 for x in g),flush=True)
    for w in W:
        for filt in ('all','charge_tail_le_0.35'):
            gs={i:[x for x in rows if 'clock'+str(w) in x and 'counter'+str(w) in x and (filt=='all' or x['charge_i']<=.35)] for i,rows in groups.items()}
            print('MATCHED',w,filt,{i:len(g) for i,g in gs.items()},flush=True)
            if not all(gs.values()): continue
            for key in ('mean','counter'+str(w),'clock'+str(w)):
                es=[]
                for test,rows in gs.items():
                    tr=[x for i,g in gs.items() if i!=test for x in g]
                    y=np.array([x['q'] for x in tr]); yt=np.array([x['q'] for x in rows])
                    if key=='mean': pred=np.full(len(rows),y.mean())
                    else:
                        X=np.array([[1,x[key]] for x in tr]); Xt=np.array([[1,x[key]] for x in rows])
                        pred=np.matmul(Xt,np.linalg.lstsq(X,y,rcond=None)[0])
                    es.append((test,round(float(np.mean(abs(pred-yt))),4),round(float(np.mean(pred-yt)),4)))
                print(key,es,'macro_MAE',round(statistics.mean(e[1] for e in es),4),flush=True)
if __name__=='__main__': run()
