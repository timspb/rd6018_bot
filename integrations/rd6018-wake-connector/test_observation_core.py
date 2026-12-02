import sqlite3
import tempfile
import unittest
from pathlib import Path
from observation_core import Sample, summarize, trend
from rd_history import read_range, latest_segment

def row(n,t,i=2.0,u=2.4,p=4.8,temp=25.0,epoch="e"):
    return Sample("rd6018.legacy",epoch,n,t,u,i,p,temp)

class CoreTests(unittest.TestCase):
    def test_charge_scope(self):
        r=summarize([row(1,0),row(2,30),row(3,60)],max_gap_s=90,legacy_charge_scope=True)
        self.assertAlmostEqual(r["qin_ah"],2/60)
        self.assertAlmostEqual(r["source_win_wh"],4.8/60)
        self.assertIsNone(r["qout_ah"])
        self.assertEqual(r["q_coverage_s"],60)

    def test_unknown_direction(self):
        r=summarize([row(1,0),row(2,30)],max_gap_s=90)
        self.assertIsNone(r["qin_ah"])
        self.assertIsNone(r["qout_ah"])

    def test_discharge(self):
        r=summarize([row(1,0,-2),row(2,30,-2)],max_gap_s=90,current_direction_qualified=True)
        self.assertAlmostEqual(r["qout_ah"],1/60)
        self.assertEqual(r["qin_ah"],0)
        self.assertAlmostEqual(r["source_wout_wh"],4.8/120)

    def test_gap_and_invalid(self):
        r=summarize([row(1,0),row(2,30),row(3,200),row(4,230,None),row(5,260)],max_gap_s=90,legacy_charge_scope=True)
        self.assertAlmostEqual(r["qin_ah"],1/60)
        self.assertEqual((r["gaps"],r["invalid_pairs"]),(1,2))
        self.assertEqual(r["q_coverage_s"],30)

    def test_direction_transition(self):
        r=summarize([row(1,0,2),row(2,30,-2),row(3,60,-2)],max_gap_s=90,current_direction_qualified=True)
        self.assertEqual(r["excluded_pairs"],1)
        self.assertAlmostEqual(r["qout_ah"],1/60)

    def test_zero_not_off(self):
        r=summarize([row(1,0,2),row(2,30,0),row(3,60,0)],max_gap_s=90,legacy_charge_scope=True)
        self.assertIsNone(r["qin_ah"])
        self.assertEqual(r["current"]["minimum"],0)

    def test_epoch_separation(self):
        with self.assertRaises(ValueError):
            summarize([row(1,0),row(2,30,epoch="other")],max_gap_s=90)

    def test_trend(self):
        r=trend([row(n,30*n,2-.3*n/120) for n in range(121)],"current_a",max_gap_s=90,min_span_s=3600)
        self.assertAlmostEqual(r["slope_per_hour"],-.3)
        self.assertAlmostEqual(r["residual_rms"],0)
        self.assertIsNone(trend([row(1,0),row(2,200),row(3,230)],"current_a",max_gap_s=90,min_span_s=30))

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            row(1,0,float("nan"))

    def test_latest_segment_rest_retained(self):
        segment,after=latest_segment([row(1,0),row(2,30),row(3,60,0,u=2.2),row(4,90,0,u=2.1)],max_gap_s=90,eligible=lambda r:r.current_a is not None and r.current_a>=.05)
        self.assertEqual([x.row_id for x in segment],[1,2])
        self.assertEqual([x.voltage_v for x in after],[2.2,2.1])

class HistoryTests(unittest.TestCase):
    def test_sqlite_range_pagination(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE sensor_history(id INTEGER PRIMARY KEY,timestamp TEXT,voltage REAL,current REAL,power REAL,temp_ext REAL)")
                c.executemany("INSERT INTO sensor_history VALUES(?,?,?,?,?,?)",[(1,"2026-12-02T00:00:00Z",2.4,2,4.8,25),(2,"2026-12-02T00:00:30+00:00",2.4,2,4.8,25),(3,"2026-12-02T00:01:00Z",2.1,0,0,None),(4,"2026-12-02T00:01:30Z",2.1,0,0,25)])
            kw=dict(start_utc="2026-12-02T00:00:00Z",end_utc="2026-12-02T00:01:30Z",epoch="e",limit=2)
            a,meta=read_range(db,**kw)
            self.assertEqual([x.row_id for x in a],[1,2])
            self.assertTrue(meta["has_more"])
            b,meta=read_range(db,**kw,after_id=meta["next_after_id"])
            self.assertEqual([x.row_id for x in b],[3])
            self.assertIsNone(b[0].temperature_c)
            self.assertFalse(meta["has_more"])
            with self.assertRaises(sqlite3.OperationalError):
                read_range(Path(d)/"nonexistent.db",**kw)
            self.assertFalse((Path(d)/"nonexistent.db").exists())

if __name__=="__main__":
    unittest.main()
