"""D34 positive NIR revisions through existing library and virtual ExecutionPort."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from runtime.charge.programs.recipe_journal import append_event

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "research_recipe_exchange.py"


def research_document(version: int, duration: int) -> dict:
    # NIR-provided offline probe values, not a physical battery method.
    return {"id": "nir_offline_interface_fixture", "version": version, "steps": [
        {"action": "set", "params": {"voltage_v": 14.6, "current_a": 1.5},
         "until": {"after_seconds": duration}},
        {"action": "off", "params": {}, "until": {"after_seconds": 2}},
    ]}


class ResearchRecipeExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.library = self.root / "user_recipes"
        self.library.mkdir()

    def cli(self, action, *argv, accepted=True):
        cmd = [sys.executable, str(CLI), action]
        if action != "capabilities":
            cmd += ["--library-root", str(self.library)]
        result = subprocess.run(cmd + list(argv), cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if accepted else 2, result.stderr)
        return json.loads(result.stdout if accepted else result.stderr)

    def test_two_nir_versions_publish_prepare_execute_existing_virtual_owner(self):
        capabilities = self.cli("capabilities")
        self.assertIn("set", capabilities["step"]["actions"])
        self.assertEqual(capabilities["step"]["bounded_cycle"],
                         "SUPPORTED_BY_EXPLICIT_STEP_EXPANSION")
        self.assertFalse(capabilities["physical_start_authorized"])
        results = []
        for version, duration in ((1, 6), (2, 10)):
            source = self.root / f"nir_v{version}.json"
            source.write_text(json.dumps(research_document(version, duration)),
                              encoding="utf-8")
            checked = self.cli("validate", "--file", str(source))
            stored = self.cli("publish", "--file", str(source))
            self.assertEqual(stored["status"], "PUBLISHED")
            self.assertEqual(checked["digest"], stored["digest"])
            self.assertFalse(stored["physical_start_authorized"])
            # Retrying the identical request does not replace the version.
            duplicate = self.cli("publish", "--file", str(source))
            self.assertEqual(duplicate["status"], "ALREADY_PUBLISHED")
            readback = self.cli("readback", "--id", "nir_offline_interface_fixture",
                                "--version", str(version))
            self.assertEqual(readback["digest"], stored["digest"])
            self.assertEqual(readback["document"]["version"], version)
            ready = self.cli("prepare", "--id", "nir_offline_interface_fixture",
                             "--version", str(version))
            self.assertEqual(ready["digest"], stored["digest"])
            self.assertFalse(ready["physical_start_authorized"])
            executed = self.cli("simulate", "--id", "nir_offline_interface_fixture",
                                "--version", str(version), "--horizon-s", "60")
            self.assertTrue(executed["completed"], executed["reason"])
            self.assertEqual(executed["reason"], "recipe_completed")
            self.assertFalse(executed["physical_actuation"])
            self.assertTrue(any(event.get("event") == "off"
                                for event in executed["events"]))
            results.append((stored["digest"], executed["end_at_s"]))
        self.assertNotEqual(results[0][0], results[1][0])
        self.assertNotEqual(results[0][1], results[1][1])
        self.assertEqual(sorted(p.name for p in (self.library /
                         "nir_offline_interface_fixture").iterdir()),
                         ["v1.json", "v2.json"])

    def test_stale_missing_or_changed_revision_fails_closed(self):
        path = self.root / "recipe.json"
        path.write_text(json.dumps(research_document(2, 6)), encoding="utf-8")
        self.assertEqual(self.cli("publish", "--file", str(path),
                                  accepted=False)["status"], "REJECTED")
        path.write_text(json.dumps(research_document(1, 6)), encoding="utf-8")
        self.cli("publish", "--file", str(path))
        path.write_text(json.dumps(research_document(1, 20)), encoding="utf-8")
        self.assertEqual(self.cli("publish", "--file", str(path),
                                  accepted=False)["status"], "REJECTED")
        self.assertEqual(self.cli("readback", "--id", "nir_offline_interface_fixture",
                                  "--version", "1")["document"]["steps"][0]["until"],
                         {"after_seconds": 6.0})

    def test_native_draft_uses_canonical_library_and_can_be_read_back(self):
        doc = {"name": "nir_native_efb", "version": 1,
               "draft": {"schema": 1, "base_recipe_id": "native_efb_normal",
                         "execution_kind": "native_authority", "overrides": {}}}
        source = self.root / "native.json"
        source.write_text(json.dumps(doc), encoding="utf-8")
        reviewed = self.cli("validate", "--kind", "native", "--file", str(source))
        saved = self.cli("publish", "--kind", "native", "--file", str(source))
        self.assertEqual((reviewed["name"], saved["status"]),
                         ("nir_native_efb", "PUBLISHED"))
        self.assertEqual(self.cli("publish", "--kind", "native", "--file",
                                  str(source))["status"], "ALREADY_PUBLISHED")
        loaded = self.cli("readback", "--kind", "native", "--id",
                          "nir_native_efb", "--version", "1")
        self.assertEqual(loaded["document"]["draft"]["base_recipe_id"],
                         "native_efb_normal")
        self.assertFalse(loaded["physical_start_authorized"])

    def test_existing_journal_status_history_result_without_new_store(self):
        journal = self.library / "_runs" / "session_77" / "events.jsonl"
        params = dict(session_id="session_77", recipe_id="experiment",
                      version=1, digest="existing-recipe-digest")
        append_event(journal, **params, event="PENDING", action_id="set_1")
        append_event(journal, **params, event="VERIFIED", action_id="set_1")
        append_event(journal, **params, event="COMPLETE", action_id="off_2")
        history = self.cli("history", "--session-id", "session_77")
        self.assertEqual([x["event"] for x in history["events"]],
                         ["PENDING", "VERIFIED", "COMPLETE"])
        # A forged/legacy COMPLETE line without the actual durable runner
        # must NOT be presented as a verified physical execution.
        self.assertEqual(self.cli("status", "--session-id", "session_77")["status"],
                         "RECONCILE")
        self.assertFalse(self.cli("result", "--session-id", "session_77")[
            "chemical_goal_qualified"])
        self.assertEqual(self.cli("status", "--session-id", "missing")["status"],
                         "NOT_FOUND")
        self.assertEqual(self.cli("history", "--session-id", "../escape",
                                  accepted=False)["status"], "REJECTED")


if __name__ == "__main__":
    unittest.main()
