from contextlib import closing
from pathlib import Path
import tempfile
import sqlite3
import unittest
from d063_history import read_managed_rest

class D063Tests(unittest.TestCase):
    def test_exact_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"relaxation.db"
            self.assertEqual(read_managed_rest(p,session_id="s")["status"],"UNAVAILABLE")
            with closing(sqlite3.connect(p)) as c:
                c.execute("""CREATE TABLE voltage_relaxation_runs(run_key TEXT, segment INTEGER,
                    session_id TEXT,battery_id TEXT,profile TEXT,continuation TEXT,safe_wait_epoch_s REAL,
                    started_at_s REAL,last_at_s REAL,status TEXT,signature_json TEXT)""")
                c.execute("""CREATE TABLE voltage_relaxation_samples(run_key TEXT,segment INTEGER,
                    timestamp_s REAL,elapsed_s REAL,battery_voltage_v REAL,battery_current_a REAL,
                    battery_temp_c REAL,source_age_s REAL)""")
                for n in (1,2):
                    c.execute("INSERT INTO voltage_relaxation_runs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                              ("key",n,"s","b","EFB","DONE",100,110,120,"closed","{}"))
                    c.execute("INSERT INTO voltage_relaxation_samples VALUES(?,?,?,?,?,?,?,?)",
                              ("key",n,110,0,12.7,0,25,1))
                c.commit()
            self.assertEqual(read_managed_rest(p,session_id="other")["status"],"NOT_FOUND")
            self.assertEqual(read_managed_rest(p,session_id="s")["status"],"AMBIGUOUS_RUN")
            r=read_managed_rest(p,session_id="s",run_key="key",segment=2)
            self.assertEqual(r["samples"][0]["battery_voltage_v"],12.7)
            self.assertFalse(r["capacity_rest_qualified_by_observer"])
if __name__=="__main__":unittest.main()
