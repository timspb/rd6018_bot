import unittest
from observation_core import Sample
from plateau import assess_current_plateau

def rows(fn, gap=None):
    return [Sample("rd","e",n,n*30,2.4,fn(n),4.8,25)
            for n in range(241) if gap is None or n not in gap]

KW=dict(window_s=3600,max_gap_s=90,slope_limit_a_h=.03,spread_limit_a=.03)
class PlateauTests(unittest.TestCase):
    def test_persistent(self):
        r=assess_current_plateau(rows(lambda n:1.2),**KW)
        self.assertEqual(r["status"],"PERSISTENT_CANDIDATE")
        self.assertFalse(r["full_charge_qualified"])
    def test_trending(self):
        r=assess_current_plateau(rows(lambda n:2.4-.2*n/120),**KW)
        self.assertEqual(r["status"],"TRENDING")
    def test_candidate(self):
        r=assess_current_plateau(rows(lambda n:1.2+max(120-n,0)*.002),**KW)
        self.assertEqual(r["status"],"CANDIDATE")
    def test_gap(self):
        r=assess_current_plateau(rows(lambda n:1.2,gap=range(150,160)),**KW)
        self.assertEqual(r["status"],"DISCONTINUOUS")
    def test_oscillatory(self):
        r=assess_current_plateau(rows(lambda n:1.2+.05*(n%2)),**KW)
        self.assertEqual(r["status"],"TRENDING")
    def test_idle_not_plateau(self):
        self.assertEqual(assess_current_plateau(rows(lambda n:0),**KW)["status"],"INSUFFICIENT")
    def test_short(self):
        self.assertEqual(assess_current_plateau(rows(lambda n:1.2)[-10:],**KW)["status"],"INSUFFICIENT")
if __name__=="__main__":unittest.main()
