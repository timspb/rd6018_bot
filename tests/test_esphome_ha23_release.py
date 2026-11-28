from pathlib import Path
import tempfile
import unittest

from tools.rd6018_ha23_release import FILES, stage, verify


class HA23SourceTests(unittest.TestCase):
    def test_complete_stage_and_no_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "stage"
            stage(Path("esphome"), dest)
            self.assertEqual({p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}, set(FILES))
            verify(Path("esphome"), dest)
            self.assertFalse((dest / "secrets.yaml").exists())
            with self.assertRaises(FileExistsError):
                stage(Path("esphome"), dest)

    def test_stale_component_and_missing_package_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "stage"
            stage(Path("esphome"), dest)
            component = dest / FILES[-1]
            component.write_bytes(component.read_bytes() + b"\n// stale")
            with self.assertRaisesRegex(ValueError, "Source differs"):
                verify(Path("esphome"), dest)
            (dest / FILES[1]).unlink()
            with self.assertRaises(FileNotFoundError):
                verify(Path("esphome"), dest)
