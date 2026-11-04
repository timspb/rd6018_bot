"""D183 source truth and unified-journal transition regression tests."""
import unittest
from datetime import datetime, timedelta, timezone

from runtime.charge.telemetry_source_evidence import summarize_sources, source_transitions


class SourceEvidenceTests(unittest.TestCase):
    @staticmethod
    def live(*, age_s: int = 2, status: str = "ok"):
        now = datetime(2026, 11, 5, tzinfo=timezone.utc)
        stamp = (now - timedelta(seconds=age_s)).isoformat()
        return now.timestamp(), {
            "output_state_code_v2": 1,
            "regulation_code": 1,
            "safety_modbus_age": 3.2,
            "_meta": {
                "output_state_code_v2": {"status": status, "last_reported": stamp},
                "regulation_code": {"status": "ok", "last_reported": stamp},
            },
        }

    def test_authoritative_source_freshness_and_missing_metadata(self):
        now, live = self.live()
        result = summarize_sources(live, now_epoch_s=now)
        self.assertEqual(result["sources"]["output_state_code_v2"]["freshness"], "fresh")
        self.assertEqual(result["sources"]["set_current"]["freshness"], "unknown")
        self.assertEqual(result["native_provenance"], "not_independently_attested")
        self.assertEqual(result["modbus"]["age_s"], 3.2)
        self.assertEqual(result["modbus"]["freshness"], "observed_age_only")

    def test_stale_and_unknown_to_fresh_transitions(self):
        now, live = self.live(age_s=55)
        stale = summarize_sources(live, now_epoch_s=now)
        self.assertEqual(stale["sources"]["output_state_code_v2"]["freshness"], "stale_or_invalid")
        live["_meta"]["output_state_code_v2"]["last_reported"] = datetime.fromtimestamp(now-1, timezone.utc).isoformat()
        fresh = summarize_sources(live, now_epoch_s=now)
        transitions = source_transitions(stale, fresh)
        self.assertEqual(len(transitions), 1)
        self.assertEqual(transitions[0]["source_key"], "output_state_code_v2")
        self.assertEqual(transitions[0]["after"], "fresh")
        self.assertEqual(source_transitions(None, fresh), [])

    def test_absent_metadata_never_claims_freshness(self):
        result = summarize_sources({"output_state_code_v2": 1, "regulation_code": 0})
        self.assertTrue(all(x["freshness"] == "unknown" for x in result["sources"].values()))
        self.assertEqual(result["modbus"]["freshness"], "unknown")

    def test_rejected_source_state_does_not_leak_status_text(self):
        now, live = self.live(status="unavailable")
        result = summarize_sources(live, now_epoch_s=now)
        self.assertEqual(result["sources"]["output_state_code_v2"]["freshness"], "stale_or_invalid")
        self.assertEqual(result["sources"]["output_state_code_v2"]["reason_code"], "freshness_rejected")


if __name__ == "__main__":
    unittest.main()
