"""D11: pilot analysis of Kumar 2019 SLA control traces; offline only."""
import csv, hashlib, json, re, statistics
from pathlib import Path
from datetime import datetime
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'sources' / 'D11' / 'MIT_Kumar2019'
FILES = {13:'bat_num13_25c_147_cycle_control.csv',21:'bat_num21_25c_269_cycle_control_2.csv',22:'bat_num22_25c_400_cycle_control_3.csv'}
WINDOWS = (10,60,300)
FMT = '%m/%d/%Y %I:%M:%S %p'
def parse(path, strict_clock=True):
    cases=[]; counts={}; reasons={}; block=[]; first=True
    def reject(key):
        reasons[key]=reasons.get(key,0)+1
    def finish():
        nonlocal first
        if not block: return
        if first:
            first=False; reject('first_discharge_no_preparation_in_file'); return
        if len(block)<3: reject('short_block'); return
        a=np.asarray([r[:3] for r in block],dtype=float)
        ids=np.flatnonzero(np.abs(a[:,1]-5.8)<=0.05)
        if not len(ids): reject('no_nominal_load'); return
        i=int(ids[0]); v=a[i:,0]; q=a[i:,2]; cur=a[i:,1]
        if not (10.4<=v[-1]<=10.52 and q[-1]>0): reject('end_not_reference_cutoff'); return
        if np.any(np.abs(cur-5.8)>0.05): reject('nonconstant_load'); return
        t0=datetime.strptime(block[i][3],FMT); te=datetime.strptime(block[-1][3],FMT); duration=(te-t0).total_seconds()
        if np.any(np.diff(q)<-0.0002): reject('counter_reset'); return
        if strict_clock and abs(duration-(len(v)-1))>2: reject('clock_disagreement'); return
        qint=float(np.sum((cur[:-1]+cur[1:])*0.5)/3600)
        if abs((q[-1]-q[0])-qint)>0.03: reject('counter_integration_disagreement'); return
        rec={'q':float(q[-1]),'q_integral':qint,'duration_s':duration,'v0':float(v[0]),'initial_q':float(q[0])}
        for w in WINDOWS:
            if strict_clock:
                if len(v)<=w: continue
                dt=(datetime.strptime(block[i+w][3],FMT)-t0).total_seconds()
                if dt!=w: continue
                vw=float(v[w])
            else:
                target=5.8*w/3600
                if q[-1]-q[0]<target: continue
                vw=float(np.interp(target,q-q[0],v))
            rec['v'+str(w)]=vw; rec['dv'+str(w)]=vw-float(v[0])
        cases.append(rec)
    with path.open(encoding='cp1252',newline='') as f:
        for row in csv.reader(f):
            tag=row[0] if row else ''
            counts[tag]=counts.get(tag,0)+1
            if tag=='Discharge(CC)' and len(row)==7:
                block.append((float(row[1]),float(row[2]),float(row[4]),row[6]))
            elif block:
                finish(); block=[]
        if block: finish()
    return cases,counts,reasons
def main(strict_clock):
    print('MODE','strict_clock' if strict_clock else 'counter_windows',flush=True)
    groups={}
    for bid,name in FILES.items():
        p=DATA/name; cases,c,r=parse(p,strict_clock); groups[bid]=cases
        print('GROUP',bid,'sha256',hashlib.sha256(p.read_bytes()).hexdigest(),'rows',c.get('Discharge(CC)',0),c.get('Charge',0),'accepted',len(cases),'rejected',r,'q_min_max',min(x['q'] for x in cases),max(x['q'] for x in cases),'integration_max_abs',max(abs(x['q']-x['initial_q']-x['q_integral']) for x in cases),flush=True)
    for w in WINDOWS:
        key='v'+str(w); delta='dv'+str(w)
        gs={i:[x for x in g if key in x] for i,g in groups.items()}
        print('WINDOW',w,'coverage',{i:len(g) for i,g in gs.items()})
        for model,keys in [('mean',[]),('v',[key]),('v_dv',[key,delta])]:
            es=[]
            for test,rows in gs.items():
                train=[x for i,g in gs.items() if i!=test for x in g]
                if not rows or not train: continue
                y=np.array([x['q'] for x in train]); yt=np.array([x['q'] for x in rows])
                if not keys: pred=np.full(len(rows),y.mean())
                else:
                    X=np.array([[1]+[x[k] for k in keys] for x in train]); Xt=np.array([[1]+[x[k] for k in keys] for x in rows]); pred=np.matmul(Xt,np.linalg.lstsq(X,y,rcond=None)[0])
                es.append((test,len(rows),float(np.mean(np.abs(pred-yt))),float(np.mean(pred-yt))))
            print(model,es,'macro_MAE',statistics.mean(e[2] for e in es),flush=True)
if __name__=='__main__':
    main(True)
    main(False)
