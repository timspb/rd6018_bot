import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.charge_watch_snapshot import summarize_charge


class ChargeWatchSnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "charge.db"
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE sensor_history "
                      "(id INTEGER PRIMARY KEY,timestamp TEXT,voltage REAL,"
                      "current REAL,power REAL,temp_ext REAL)")
        self.now = datetime(2026, 11, 5, 9, 0, tzinfo=timezone.utc)

    def sample(self, offset, voltage, current, temp):
        when = (self.now + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO sensor_history (timestamp,voltage,current,power,temp_ext) "
                      "VALUES (?,?,?,?,?)", (when, voltage, current, voltage*current, temp))

    def test_fresh_charge_trend_preserves_file_and_data(self):
        self.sample(-1800, 14.5, 2.1, 25)
        self.sample(-900, 14.7, 1.5, 27)
        self.sample(-5, 14.83, 1.04, 28)
        before = self.path.read_bytes()
        outcome = summarize_charge(self.path, now=self.now)
        self.assertEqual(outcome["status"], "FRESH")
        self.assertEqual(outcome["sample_count"], 3)
        self.assertAlmostEqual(outcome["output_voltage_v"]["delta"], .33)
        self.assertAlmostEqual(outcome["output_current_a"]["delta"], -1.06)
        self.assertEqual(outcome["external_temperature_c"]["maximum"], 28)
        self.assertEqual(self.path.read_bytes(), before)

    def test_stale_sample_is_not_claimed_fresh(self):
        self.sample(-3600, 14.8, 1.2, 26)
        self.assertEqual(summarize_charge(self.path, now=self.now)["status"], "STALE")

    def test_empty_database(self):
        self.assertEqual(summarize_charge(self.path, now=self.now)["status"], "NO_SAMPLES")

    def test_future_timestamp_detected(self):
        self.sample(300, 14, 0, 25)
        self.assertEqual(summarize_charge(self.path, now=self.now)["status"], "CLOCK_DISAGREEMENT")

    def test_invalid_window_and_symlink(self):
        with self.assertRaises(ValueError):
            summarize_charge(self.path, window_minutes=0, now=self.now)
        link = self.path.parent / "link.db"
        link.symlink_to(self.path)
        with self.assertRaises(ValueError):
            summarize_charge(link, now=self.now)


if __name__ == "__main__":
    unittest.main()
