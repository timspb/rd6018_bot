import sqlite3,tempfile,unittest
from pathlib import Path
from rd_history import utc_string
from research_events import ResearchScope
from incremental_history import IncrementalHistory
from history_query import query

START=1796190000
class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/"db"
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE sensor_history(id INTEGER PRIMARY KEY,timestamp TEXT,voltage REAL,current REAL,power REAL,temp_ext REAL)")
        self.scope=ResearchScope.parse(dict(epoch="fixture",start_utc=utc_string(START),voltage_min=1.5,voltage_max=3.,window_s=3600,slope_limit=.03,spread_limit=.03))
    def tearDown(self): self.tmp.cleanup()
    def append(self,rows):
        with sqlite3.connect(self.db) as c:
            c.executemany("INSERT INTO sensor_history VALUES(?,?,?,?,?,?)",[(n,utc_string(START+t),v,i,p,25.) for n,t,v,i,p in rows])
    def test_equal_full_query(self):
        a=IncrementalHistory(self.db,self.scope,page_size=100,max_pages=4)
        self.append([(n+1,n*30,2.4,2.4-n*.003,4.8) for n in range(241)])
        now=START+7240
        r=a.poll(now)
        full=query(self.db,start_utc=self.scope.start_utc,end_utc=utc_string(now),epoch="fixture",legacy_charge_scope=True,voltage_min=1.5,voltage_max=3.,plateau_slope=.03,plateau_spread=.03)
        self.assertAlmostEqual(r["summary"]["qin_ah"],full["summary"]["qin_ah"])
        self.assertEqual(r["summary"]["samples"],241)
        self.assertEqual(r["plateau"]["status"],full["plateau"]["status"])
        self.assertEqual(a.poll(now),r)
        self.append([(242,7230,2.1,0.,0.)])
        stopped=a.poll(START+7260)
        self.assertEqual(stopped["trailing_count"],1)
        self.assertAlmostEqual(stopped["summary"]["qin_ah"],r["summary"]["qin_ah"])
        self.append([(243,7260,2.4,1.,2.4),(244,7290,2.4,1.,2.4)])
        fresh=a.poll(START+7320)
        self.assertEqual(fresh["summary"]["samples"],2)
        self.assertAlmostEqual(fresh["summary"]["qin_ah"],1/120)
    def test_budget_and_anchor(self):
        a=IncrementalHistory(self.db,self.scope,page_size=2,max_pages=1)
        self.append([(n+1,n*30,2.4,1.,2.4) for n in range(5)])
        self.assertIsNone(a.poll(START+160))
        self.assertIsNone(a.poll(START+160))
        self.assertEqual(a.poll(START+160)["summary"]["samples"],5)
        with sqlite3.connect(self.db) as c:c.execute("UPDATE sensor_history SET current=2 WHERE id=5")
        self.assertIsNone(a.poll(START+160))
        self.assertEqual(a.cursor,0)
    def test_time_gap_and_missing(self):
        a=IncrementalHistory(self.db,self.scope)
        self.append([(1,0,2.4,1.,2.4),(2,30,2.4,1.,2.4),(3,150,2.4,1.,2.4),(4,180,2.4,None,None)])
        r=a.poll(START+200)
        self.assertEqual(r["summary"]["samples"],1)
        self.assertIsNone(r["summary"]["qin_ah"])
        self.assertEqual(r["trailing_count"],1)
if __name__=="__main__":unittest.main()
