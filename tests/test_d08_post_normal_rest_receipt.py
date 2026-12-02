"""One-writer CAS provenance after independently verified physical NORMAL OFF."""
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation, RECEIPT_KEY,
)


def terminal():
    return {
        "stage": "Done", "completion_kind": "terminal", "output_intent": "off",
        "terminal_session_id": "s1", "v2_trace_session_id": "s1",
        "v2_battery_id": "b1", "saved_at": 1000.,
        "start_transaction_generation": 1,
    }


class NormalPostOffReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "charge_session.json"
        self.host = SimpleNamespace(_v2_trace_session_id="s1", _v2_battery_id="b1")
        self.witness = "execution-port-off:simulated-native-ack"

    def write(self, data=None):
        self.path.write_text(json.dumps(terminal() if data is None else data))

    def stamp(self, **kw):
        return persist_normal_terminal_off_observation(
            self.host, witness=self.witness, observed_at_s=1001.,
            session_file=self.path, **kw,
        )

    def test_exact_done_receipt_after_native_verified_off(self):
        self.write()
        self.assertTrue(self.stamp())
        doc = json.loads(self.path.read_text())
        self.assertEqual(doc[RECEIPT_KEY]["off_witness"], self.witness)
        self.assertEqual(doc[RECEIPT_KEY]["session_id"], "s1")
        self.assertIs(doc[RECEIPT_KEY]["model_full_charge_qualified"], False)
        self.assertIs(doc[RECEIPT_KEY]["postcharge_rest_qualified"], False)
        self.assertIs(doc[RECEIPT_KEY]["authorizes_next_stage"], False)
        stable = self.path.read_bytes()
        self.assertFalse(self.stamp())
        self.assertEqual(self.path.read_bytes(), stable)

    def test_absence_wrong_battery_stale_or_pending_never_writes(self):
        variations = (
            {"stage": "Main Charge"}, {"completion_kind": "storage"},
            {"output_intent": "on"}, {"terminal_session_id": "s2"},
            {"v2_trace_session_id": "s2"}, {"v2_battery_id": "b2"},
            {"saved_at": 10.}, {"saved_at": 1002.},
            {"start_transaction_pending_v1": {"phase": "START_PENDING"}},
        )
        for variant in variations:
            with self.subTest(variant=variant):
                document = {**terminal(), **variant}
                self.write(document)
                original = self.path.read_bytes()
                self.assertFalse(self.stamp())
                self.assertEqual(self.path.read_bytes(), original)
        self.path.unlink()
        self.assertFalse(self.stamp())
        self.assertFalse(self.path.exists())

    def test_cas_conflict_does_not_replace_new_start(self):
        self.write()
        with patch(
            "application.main_post_off_rest_receipt.compare_replace_session",
            side_effect=lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("synthetic CAS collision")),
        ):
            with self.assertRaises(RuntimeError):
                self.stamp()
        self.assertNotIn(RECEIPT_KEY, json.loads(self.path.read_text()))

    def test_unqualified_evidence_is_never_written(self):
        self.write()
        for invalid in ("", "simulated:off", 1, None):
            with self.subTest(invalid=invalid):
                self.assertFalse(persist_normal_terminal_off_observation(
                    self.host, witness=invalid, observed_at_s=1001.,
                    session_file=self.path))
        self.assertNotIn(RECEIPT_KEY, json.loads(self.path.read_text()))
