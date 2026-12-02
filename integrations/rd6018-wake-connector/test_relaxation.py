import unittest
from observation_core import Sample
from relaxation import analyze_rest
O=1796196000
KW=dict(origin_s=O,max_gap_s=90,voltage_min=1.5,voltage_max=3.0,current_limit_a=.03)
def row(n,offset,voltage=2.2,current=0.,epoch="e"):
    return Sample("rd6018.legacy",epoch,n,O+offset,voltage,current,0.,26.)
class RestTests(unittest.TestCase):
    def test_trace(self):
        rows=[row(n,n*30,2.2-n*.001) for n in range(121)]
        r=analyze_rest(rows,**KW)
        self.assertEqual(r["status"],"OBSERVED")
        self.assertAlmostEqual(r["windows"]["300_900s"]["slope_mv_min"],-2.)
        self.assertFalse(r["physical_off_qualified"])
        self.assertFalse(r["capacity_rest_qualified"])
    def test_late_start(self):
        r=analyze_rest([row(1,180),row(2,210)],**KW)
        self.assertEqual(r["status"],"INTERRUPTED")
        self.assertEqual(r["sample_count"],0)
    def test_interruption_never_reopens(self):
        r=analyze_rest([row(1,0),row(2,30),row(3,60,current=1),row(4,90)],**KW)
        self.assertEqual(r["sample_count"],2)
        self.assertEqual(r["status"],"INTERRUPTED")
    def test_unknown_voltage(self):
        r=analyze_rest([row(1,0),row(2,30,None),row(3,60)],**KW)
        self.assertEqual(r["sample_count"],1)
    def test_zero_projection_not_voltage(self):
        r=analyze_rest([row(1,0,0.)],**KW)
        self.assertEqual(r["sample_count"],0)
    def test_epoch(self):
        r=analyze_rest([row(1,0),row(2,30,epoch="new")],**KW)
        self.assertEqual(r["status"],"INTERRUPTED")
if __name__=="__main__":unittest.main()
