import json
import tempfile
import unittest
from pathlib import Path

from tools.d188_release_lineage_audit import audit_release_lineage, _canonical_digest
from tools.node104_d090_transaction import inventory


class D188LineageAuditTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / "app").mkdir()
        (self.root / "venv").mkdir()
        (self.root / "app" / "bot.py").write_text("value = 1\n")
        (self.root / "venv" / "python").write_bytes(b"python")
        self._json("D090_TRANSACTION.json", {"phase": "STARTED"})
        import hashlib
        self.legacy_sha = hashlib.sha256((self.root / "D090_TRANSACTION.json").read_bytes()).hexdigest()
        self.slots = ("d144", "d162", "d166")
        for number, slot in enumerate(self.slots):
            source = f"{number+1:040x}"
            identity = {"schema": "D144_RELEASE_IDENTITY_V1",
                        "source_sha": source, "candidate_identity_sha256": "a" * 64}
            tx = f"{number+1:032x}"
            self._json(slot.upper() + "_TRANSACTION.json", {
                "schema": "D144_STATE_PRESERVING_V1", "phase": "COMMITTED",
                "transaction": tx, "backup": slot + "-backup",
                "legacy_sha256": self.legacy_sha,
                "release_identity": identity,
                "candidate": {part: inventory(self.root / part) for part in ("app", "venv")}})
            self._json(slot.upper() + "_INSTALLED_RELEASE.json", {**identity, "transaction": tx})

    def _json(self, name, obj):
        (self.root / name).write_text(json.dumps(obj, sort_keys=True) + "\n")

    def test_exact_install_and_preimage_digests(self):
        result = audit_release_lineage(self.root)
        self.assertEqual(len(result["releases"]), 3)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["safe_to_activate"])
        self.assertEqual(result["installed"]["venv"]["additional_runtime_cache"], 0)
        self.assertEqual(result["installed"]["app"]["live_inventory_sha256"],
                         _canonical_digest(inventory(self.root / "app")))

    def test_python_runtime_cache_allowed_but_source_drift_forbidden(self):
        cache = self.root / "app" / "__pycache__"
        cache.mkdir()
        (cache / "bot.cpython-311.pyc").write_bytes(b"runtime bytecode")
        result = audit_release_lineage(self.root)
        self.assertEqual(result["installed"]["app"]["additional_runtime_cache"], 2)
        (self.root / "app" / "bot.py").write_text("value = 99\n")
        with self.assertRaisesRegex(ValueError, "app candidate drift"):
            audit_release_lineage(self.root)

    def test_noncache_extra_rejected(self):
        (self.root / "app" / "new.py").write_text("x=1")
        with self.assertRaisesRegex(ValueError, "app candidate drift"):
            audit_release_lineage(self.root)

    def test_venv_extra_rejected(self):
        (self.root / "venv" / "changed").write_bytes(b"unexpected")
        with self.assertRaisesRegex(ValueError, "venv candidate drift"):
            audit_release_lineage(self.root)

    def test_legacy_d090_tampering_rejected(self):
        self._json("D090_TRANSACTION.json", {"phase": "COMMITTED"})
        with self.assertRaisesRegex(ValueError, "historical D090"):
            audit_release_lineage(self.root)

    def test_release_identity_tampering_rejected(self):
        p = self.root / "D166_INSTALLED_RELEASE.json"
        obj = json.loads(p.read_text())
        obj["source_sha"] = "f" * 40
        self._json(p.name, obj)
        with self.assertRaisesRegex(ValueError, "d166 committed release"):
            audit_release_lineage(self.root)

    def test_invalid_slots_rejected(self):
        for slots in (("d144", "d144"), ("../x",), ()):
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                audit_release_lineage(self.root, slots=slots)

    def test_does_not_change_durable_bytes(self):
        before = {p.name: p.read_bytes() for p in self.root.glob("*.json")}
        audit_release_lineage(self.root)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.json")})


if __name__ == "__main__":
    unittest.main()
