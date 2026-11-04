from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from tools.d140_disk_guard import assess, require_capacity, project_successor_capacity, CapacityBlocked, RESERVE_BYTES, OVERHEAD_BYTES


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="d140-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "installed"
        self.root.mkdir()
        (self.root / "app").mkdir()
        (self.root / "venv").mkdir()
        (self.root / "candidate").mkdir()
        (self.root / "app" / "bot.py").write_bytes(b"old")
        (self.root / "venv" / "python").write_bytes(b"old venv")

    def test_low_space_blocks(self):
        before = {p.as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertRaisesRegex(CapacityBlocked, "before service stop"):
            require_capacity(self.root, self.root / "candidate",
                             disk_usage=lambda _: SimpleNamespace(free=RESERVE_BYTES))
        self.assertEqual(before, {p.as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_capacity_pass_only_above_full_required(self):
        initial = assess(self.root, self.root / "candidate",
                         disk_usage=lambda _: SimpleNamespace(free=0))
        required = initial["minimum_free_bytes"]
        self.assertGreaterEqual(required, RESERVE_BYTES + OVERHEAD_BYTES)
        self.assertFalse(assess(self.root, self.root / "candidate",
                                disk_usage=lambda _: SimpleNamespace(free=required-1))["capacity_pass"])
        self.assertTrue(require_capacity(self.root, self.root / "candidate",
                                disk_usage=lambda _: SimpleNamespace(free=required))["capacity_pass"])

    def test_prestage_capacity_projection_requires_space_for_two_copies_and_backup(self):
        before = {p.as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        projection = project_successor_capacity(
            self.root, disk_usage=lambda _: SimpleNamespace(free=RESERVE_BYTES))
        self.assertTrue(projection["read_only"])
        self.assertFalse(projection["activation_authorized"])
        self.assertFalse(projection["estimated_capacity_pass"])
        self.assertLess(projection["projected_margin_bytes"], 0)
        self.assertEqual(before, {p.as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_prestage_capacity_estimate_preserves_existing_guard(self):
        first = project_successor_capacity(
            self.root, disk_usage=lambda _: SimpleNamespace(free=0))
        minimum = (first["estimated_stage_bytes"] + first["estimated_candidate_bytes"]
                   + first["required_free_before_backup_bytes"])
        fail = project_successor_capacity(
            self.root, disk_usage=lambda _: SimpleNamespace(free=minimum - 1))
        passed = project_successor_capacity(
            self.root, disk_usage=lambda _: SimpleNamespace(free=minimum))
        self.assertFalse(fail["estimated_capacity_pass"])
        self.assertTrue(passed["estimated_capacity_pass"])
        self.assertEqual(passed["projected_margin_bytes"], 0)

    def test_prestage_capacity_projection_rejects_invalid_root(self):
        with self.assertRaises(CapacityBlocked):
            project_successor_capacity(
                self.root, stage_multiplier=0,
                disk_usage=lambda _: SimpleNamespace(free=2**30))

    def test_candidate_symlink_refused(self):
        link = self.root / "link"
        link.symlink_to(self.root / "candidate", target_is_directory=True)
        with self.assertRaises(CapacityBlocked):
            require_capacity(self.root, link)

    def test_app_symlink_refused(self):
        (self.root / "app" / "external").symlink_to(self.root / "venv" / "python")
        result = assess(self.root, self.root / "candidate",
                        disk_usage=lambda _: SimpleNamespace(free=2**40))
        self.assertTrue(result["capacity_pass"])


if __name__ == "__main__":
    unittest.main()
