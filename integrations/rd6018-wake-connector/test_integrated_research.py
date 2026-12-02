import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
from connector import Outbox
from observer import run
from rd_history import utc_string

class IntegratedResearch(unittest.TestCase):
    def test_existing_outbox_heartbeat_and_research_transition(self):
        now=datetime(2026,12,2,10,tzinfo=timezone.utc).timestamp()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"history.db"; spool=root/"spool.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE sensor_history(id INTEGER PRIMARY KEY,timestamp TEXT,voltage REAL,current REAL,power REAL,temp_ext REAL)")
                c.executemany("INSERT INTO sensor_history VALUES(?,?,?,?,?,?)",
                              [(n+1,utc_string(now-7200+30*n),2.4,1.2,2.88,25.) for n in range(240)])
            config=root/"config.json"
            config.write_text(json.dumps(dict(spool_path=str(spool),poll_interval_s=20,summary_interval_s=900,report_idle=True,
                 research=dict(epoch="fixture",start_utc=utc_string(now-7200),voltage_min=1.5,voltage_max=3.0,window_s=3600,slope_limit=.03,spread_limit=.03))))
            snapshot=dict(voltage_v=2.4,current_a=1.2,temperature_external_c=25.,freshness_known=True,freshness_s=30,guard_state="ok",service_state="running",control_mode="hands_off",program_active=False)
            with patch("observer.DB",db),patch("observer.snapshot",return_value=snapshot),patch("observer.journal_errors",return_value=[]),patch("observer.time.time",return_value=now),patch("observer.signal.signal"):
                run(config,once=True,offline=True)
            with sqlite3.connect(db) as c:
                c.execute("INSERT INTO sensor_history VALUES(?,?,?,?,?,?)",(241,utc_string(now),2.1,0.,0.,25.))
            with patch("observer.DB",db),patch("observer.snapshot",return_value={**snapshot,"current_a":0.}),patch("observer.journal_errors",return_value=[]),patch("observer.time.time",return_value=now+20),patch("observer.signal.signal"):
                run(config,once=True,offline=True)
            box=Outbox(spool,2000,14*86400)
            try:
                events=box.pending(100)
                heart=next(e for e in events if e.event_type=="charger.heartbeat")
                self.assertEqual(heart.payload["research_state"],"charge_observed")
                self.assertGreater(heart.payload["research_qin_ah"],2)
                ceased=[e for e in events if e.event_type=="research.charge_signal_ceased"]
                self.assertEqual(len(ceased),1)
                self.assertNotIn("output_state",ceased[0].payload)
                self.assertEqual(ceased[0].payload["research_epoch"],"fixture")
                self.assertEqual(heart.payload["research_plateau"],"PERSISTENT_CANDIDATE")
            finally:box.close()
if __name__=="__main__":unittest.main()
