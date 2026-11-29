"""D177 regression: historical read-only SQLite replay, with no hardware I/O."""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from runtime.replay.hybrid_delta_trial import HybridDeltaTrialRecipe
from tools.replay_hybrid_delta_trial import replay


class ReplayTests(unittest.TestCase):
    def test_cc_decline_detected_without_off_authority(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.db"
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE sensor_history (timestamp TEXT, voltage REAL, current REAL)")
            base = datetime(2026, 11, 4, tzinfo=timezone.utc)
            rows = [((base + timedelta(seconds=t)).isoformat(), 16.65 - .18 * t / 2700, 3.06)
                    for t in range(0, 2701, 30)]
            conn.executemany("INSERT INTO sensor_history VALUES (?,?,?)", rows)
            conn.commit()
            conn.close()
            result = replay(path, rows[0][0], rows[-1][0], "cc", HybridDeltaTrialRecipe())
            self.assertEqual(result["samples"], len(rows))
            self.assertIsNotNone(result["first_candidate"])
            self.assertEqual(result["invalid_samples"], 0)
            self.assertFalse(result["actuation_authority"])
            self.assertFalse(result["last"]["eligible_to_stop"])

    def test_invalid_history_does_not_fabricate_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.db"
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE sensor_history (timestamp TEXT, voltage REAL, current REAL)")
            conn.execute("INSERT INTO sensor_history VALUES ('2026-11-04T00:00:00Z',NULL,3.0)")
            conn.commit()
            conn.close()
            result = replay(path, "2026-11-04", "2026-11-05", "cc", HybridDeltaTrialRecipe())
            self.assertEqual(result["invalid_samples"], 1)
            self.assertIsNone(result["first_candidate"])
            self.assertFalse(result["actuation_authority"])


if __name__ == "__main__":
    unittest.main()
