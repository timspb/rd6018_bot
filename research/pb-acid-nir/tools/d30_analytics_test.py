"""D30 synthetic evidence tests; none are measurements of actual batteries."""
from dataclasses import replace
import unittest
from d30_observation import Sample,Interval,summarize
from d30_assessment import discharge_shape,capacity,compare_cycles,retention_report,service_advice
from d13_discharge_policy_offline import Decision,Reason,Result
from d18_service_contract import CycleFacts,ServiceFacts,Gain,Cycle,Service
ID=("b","rev1","session")
def sample(t,u=12.,i=-2.,**kw):
    x=Sample(*ID,"phase","epoch","BW",int(t),t,u,i,True)
    return replace(x,**kw)
def edge(a,b,**kw):
    return Interval(a,b,True)
def trace(n,fn):
    s=[sample(t,u=fn(t)) for t in range(n+1)]
    return [edge(a,b) for a,b in zip(s,s[1:])]
def summ(edges,end=3600,gap=3600):
    return summarize(edges,identity=ID,start=0,end=end,max_gap=gap)
def shape(e):
    return discharge_shape(e,target=2.,tol=.05,eps=.01,cut=10.5,fast=5,slow=60,slope=.03)
class Test(unittest.TestCase):
    def test_signed_gross(self):
        c=edge(sample(0,i=2,source="RD"),sample(1800,i=2,source="RD",sequence=1))
        d=edge(sample(1800,segment="load",sequence=0),sample(3600,segment="load",sequence=1))
        b=summ([c,d])
        self.assertEqual((b.qin,b.qout,b.win,b.wout),(1,1,12,12))
        self.assertTrue(b.complete)
        self.assertEqual(b.ratios(True),(1,1,1))
        self.assertIsNone(b.ratios(False))
    def test_missing_and_overlap(self):
        a=edge(sample(0),sample(1))
        b=edge(sample(2),sample(3))
        r=summ([a,b],3)
        self.assertFalse(r.complete);self.assertEqual(r.missing_s,1)
        self.assertIsNone(r.ratios(True))
        r=summ([a,a,edge(sample(1),sample(2))],2)
        self.assertFalse(r.complete);self.assertEqual(r.rejected,1)
        self.assertAlmostEqual(r.qout,4/3600)
    def test_invalid_boundaries(self):
        a=sample(0);b=sample(1)
        for x in (replace(b,epoch="new"),replace(b,source="RD"),
                  replace(b,segment="new"),replace(b,revision="other"),
                  replace(b,sequence=0),replace(b,qualified=False),
                  replace(b,i=2),replace(b,u=float("nan"))):
            with self.subTest(x=x):
                r=summ([edge(a,x)],1)
                self.assertFalse(r.complete);self.assertEqual(r.qout,0)
                self.assertEqual(r.missing_s,1)
    def test_replay_after_gap(self):
        a=edge(sample(0),sample(1))
        b=edge(sample(2,sequence=0),sample(3,sequence=1))
        r=summ([a,b],3)
        self.assertEqual(r.rejected,1)
        self.assertAlmostEqual(r.qout,2/3600)
    def test_shape(self):
        flat=trace(180,lambda t:12.5)
        f=shape(flat)
        self.assertFalse(f.knee_candidate);self.assertFalse(f.raw_endpoint)
        knee=trace(180,lambda t:12.5-.0001*t-.004*max(t-100,0))
        self.assertTrue(shape(knee).knee_candidate)
        step=trace(180,lambda t:12.5 if t<180 else 10.3)
        self.assertTrue(shape(step).raw_endpoint)
        self.assertEqual(shape(step).eta_s,0)
        self.assertIsNone(shape(knee[:-1]+[replace(knee[-1],qualified=False)]).knee_candidate)
        self.assertIsNone(shape(knee[-3:]).eta_s)
    def test_capacity_and_cycle(self):
        b=summ([edge(sample(0,i=-40),sample(3600,i=-40,sequence=1))])
        dec=Decision(Reason.ENDPOINT,Result.CANDIDATE,True)
        args=dict(battery="b",revision="rev1",protocol="CC",reference="baseline",error_ah=1,
                  off_proven=True,post_stop_bounds=True,method_valid=True)
        a=capacity(b,dec,**args)
        self.assertEqual(a.measure.q,40)
        self.assertIsNone(capacity(b,dec,**(args|{"battery":"another"})))
        self.assertIsNone(capacity(replace(b,qout=0),dec,**args))
        for flag in ("off_proven","post_stop_bounds","method_valid"):
            self.assertIsNone(capacity(b,dec,**(args|{flag:False})))
        self.assertIsNone(capacity(replace(b,complete=False),dec,**args))
        c=capacity(replace(b,qout=44),dec,**(args|{"reference":"after"}))
        facts=CycleFacts(function="INSUFFICIENT",next_basis=True)
        self.assertEqual(compare_cycles(a,c,conditions_matched=True,min_gain=1,min_loss=1,facts=facts),
                         (Gain.IMPROVED,(2,6),Cycle.NEXT))
        self.assertEqual(compare_cycles(a,c,conditions_matched=False,min_gain=1,min_loss=1,facts=facts)[0],Gain.UNKNOWN)
        self.assertEqual(compare_cycles(a,replace(c,revision="new"),conditions_matched=True,min_gain=1,min_loss=1,facts=facts)[0],Gain.UNKNOWN)
        self.assertEqual(compare_cycles(a,c,conditions_matched=True,min_gain=1,min_loss=1,facts=replace(facts,function="ADEQUATE"))[2],Cycle.USE)
        self.assertIsNone(retention_report(a,c,conditions_matched=True,storage_qualified=False,days=30))
        self.assertEqual(retention_report(c,a,conditions_matched=True,storage_qualified=True,days=30)["loss_bounds"],(2,6))
    def test_advice(self):
        self.assertIs(service_advice(ServiceFacts(function="ADEQUATE",need_charge=False)),Service.USE)
        self.assertIs(service_advice(ServiceFacts(unsafe=True)),Service.SAFETY)
        self.assertIs(service_advice(ServiceFacts(mandatory_valid=False)),Service.REVIEW)
if __name__=="__main__":unittest.main(verbosity=2)
