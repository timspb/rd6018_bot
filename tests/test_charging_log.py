import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import charging_log


class ChargingLogTests(unittest.TestCase):
    def test_default_log_file_uses_explicit_state_directory(self):
        with patch.dict(os.environ, {"RD6018_STATE_DIR": "/var/lib/rd6018"}):
            self.assertEqual(
                charging_log._default_log_file(),
                os.path.join("/var/lib/rd6018", "charging_history.log"),
            )

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.log_path = Path(self._tmpdir.name) / "charging_history.log"

        self.logger = logging.getLogger("charging_history")
        self.original_handlers = self.logger.handlers[:]
        for handler in self.original_handlers:
            self.logger.removeHandler(handler)

        self.original_log_file = charging_log.LOG_FILE
        self.original_charge_logger = charging_log._charge_logger
        charging_log.LOG_FILE = str(self.log_path)
        charging_log._charge_logger = None
        self.addCleanup(self._restore_logging)

    def _restore_logging(self):
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass

        charging_log.LOG_FILE = self.original_log_file
        charging_log._charge_logger = self.original_charge_logger
        for handler in self.original_handlers:
            self.logger.addHandler(handler)

    def test_old_charging_history_lines_are_never_trimmed(self):
        old = "[2020-01-01 00:00:00] | Idle | history line\\n"
        current = "[2026-11-05 09:00:00] | Idle | recent line\\n"
        self.log_path.write_text(old + current, encoding="utf-8")
        before = self.log_path.read_bytes()
        self.assertEqual(charging_log.trim_log_older_than_days(1), 0)
        self.assertEqual(self.log_path.read_bytes(), before)

    def test_rotation_preserves_every_archive_even_with_zero_keep(self):
        # Rotated archives are evidence, not a limited cache.
        original = self.log_path.with_name(self.log_path.name + ".old.bak")
        original.write_bytes(b"previous-charge")
        self.log_path.write_text(
            "[2020-01-01 00:00:00] | Idle | 0 | 0 | 0 | 0 | OLDEST\\n",
            encoding="utf-8",
        )
        self.assertTrue(charging_log.rotate_if_needed(
            max_bytes=1, keep_archives=0, preserve_current_session=False
        ))
        self.assertEqual(original.read_bytes(), b"previous-charge")
        first = [p for p in self.log_path.parent.glob("charging_history.log.*.bak")
                 if p != original]
        self.assertEqual(len(first), 1)
        self.assertIn(b"OLDEST", first[0].read_bytes())
        self.log_path.write_text(
            "[2020-01-02 00:00:00] | Idle | 0 | 0 | 0 | 0 | NEWER\\n",
            encoding="utf-8",
        )
        self.assertTrue(charging_log.rotate_if_needed(
            max_bytes=1, keep_archives=0, preserve_current_session=False
        ))
        newer = [p for p in self.log_path.parent.glob("charging_history.log.*.bak")
                 if p != original and p != first[0]]
        self.assertEqual(len(newer), 1)
        self.assertIn(b"OLDEST", first[0].read_bytes())
        self.assertIn(b"NEWER", newer[0].read_bytes())

    def test_session_header_marks_current_session_start(self):
        self.log_path.write_text(
            "[2026-01-01 00:00:00] | Idle         |  0.00 |  0.00 |   0.0 |   0.00 | RESTORE | old\n",
            encoding="utf-8",
        )

        charging_log.log_session_header(
            "start",
            "Main Charge",
            0.0,
            0.0,
            0.0,
            0.0,
            "EFB",
            60,
            "Main 14.8V; 0.3A/3h -> Mix 16.5V.",
            meta={"session_reason": "User Command"},
        )
        charging_log.log_event("Main Charge", 14.8, 1.2, 25.0, 1.0, "TRACK")

        events = charging_log.get_recent_events(10)

        self.assertEqual(len(events), 2)
        self.assertTrue(events[0].endswith("SESSION_START | kind=start | profile=EFB | capacity_ah=60 | rules=Main 14.8V; 0.3A/3h -> Mix 16.5V. | session_reason=User Command"))
        self.assertNotIn("RESTORE | old", "\n".join(events))

    def test_consecutive_duplicates_are_collapsed(self):
        charging_log.log_session_header(
            "start",
            "Main Charge",
            0.0,
            0.0,
            0.0,
            0.0,
            "Ca/Ca",
            60,
            "Main 14.7V; 0.3A/3h -> Mix 16.5V.",
        )
        for _ in range(3):
            charging_log.log_event("Main Charge", 14.8, 0.1, 25.0, 2.0, "EMERGENCY_UNAVAILABLE")

        events = charging_log.get_recent_events(10)

        self.assertTrue(any("(x3)" in event for event in events))

    def test_internal_v2_start_markers_do_not_hide_prior_stages(self):
        charging_log.log_session_header(
            "start",
            "Main Charge",
            0.0,
            0.0,
            0.0,
            0.0,
            "AGM",
            90,
            "Main 14.4V -> 15.0V",
        )
        charging_log.log_event("Main Charge", 14.6, 0.2, 25.0, 1.0, "V2_AGM_STEP_2")
        charging_log.log_event("Main Charge", 14.8, 0.1, 25.0, 1.2, "START | V2_AUTHORITATIVE")
        charging_log.log_event("Main Charge", 14.8, 0.1, 25.0, 1.3, "V2_AGM_STEP_3")

        events = charging_log.get_recent_events(10)

        self.assertEqual(len(events), 4)
        self.assertIn("V2_AGM_STEP_2", "\n".join(events))
        self.assertIn("V2_AUTHORITATIVE", "\n".join(events))
        self.assertIn("V2_AGM_STEP_3", "\n".join(events))

    def test_repeated_auto_restore_start_marker_does_not_hide_prior_stages(self):
        charging_log.log_session_header(
            "start",
            "Main Charge",
            0.0,
            0.0,
            0.0,
            0.0,
            "AGM",
            90,
            "Main 14.4V -> 15.0V",
        )
        charging_log.log_event("Main Charge", 14.8, 0.2, 25.0, 1.0, "V2_AGM_STEP_3")
        charging_log.log_event(
            "Main Charge", 14.8, 0.2, 25.0, 1.0,
            "START | Емкость: 90Ah | profile=AGM | Auto-restore",
        )
        charging_log.log_event(
            "Main Charge", 14.8, 0.2, 25.0, 1.0,
            "START | Емкость: 90Ah | profile=AGM | Auto-restore",
        )

        events = charging_log.get_recent_events(10)

        self.assertEqual(len(events), 3)
        self.assertIn("V2_AGM_STEP_3", "\n".join(events))


if __name__ == "__main__":
    unittest.main()
