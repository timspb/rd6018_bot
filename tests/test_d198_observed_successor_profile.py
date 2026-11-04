import json
import unittest
from pathlib import Path

from tools.node104_d124_release_profile import load_software_release_profile
from tools.node104_release_admission import classify

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "docs/operations/evidence/D198_D194_TO_D197_PROFILE_DRAFT.json"
PREVIOUS = "4e7f65bd025f4857708cc2af7d4875655cd1c0b2"
TARGET = "2699cdac2dd4894d5432ed055f4bc879094b905f"


class D198ProfileTests(unittest.TestCase):
    def test_loader_and_control_classification(self):
        pin, observed, record = load_software_release_profile(PROFILE)
        self.assertEqual(pin.old_source_sha, PREVIOUS)
        self.assertEqual(pin.source_sha, TARGET)
        self.assertEqual(observed, "fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047")
        self.assertEqual(record["schema"], 2)
        self.assertEqual(record["mode"], "python_control_change")
        self.assertEqual(record["changed_paths"], sorted(set(record["changed_paths"])))
        self.assertIn("runtime/startup_recovery.py", record["changed_paths"])
        self.assertIn("tools/node104_d194_successor_entrypoint.py", record["changed_paths"])
        result = classify(record["changed_paths"])
        self.assertEqual(result.classification, "python_control_change")
        self.assertTrue(result.requires_fresh_native_off)
        self.assertTrue(result.requires_d090_rollback)
        self.assertFalse(result.requires_repeat_all_physical_cases)

    def test_frozen_source_and_safety_pins(self):
        raw = json.loads(PROFILE.read_text(encoding="utf-8"))
        pin = raw["pin"]
        self.assertEqual(pin["source_archive_sha256"],
                         "b8166e92042e8f206d8f69d94bcaef40c94622f514fd723eac9ad8ea1ffa3dda")
        self.assertEqual(pin["staging_manifest_sha256"],
                         "f6cd85b99e8c2d660b8e91c25346b46da4c2cf38f986210b218282a4f08f71a6")
        self.assertEqual(pin["edge_lease_ttl_s"], 900)
        self.assertEqual(pin["edge_renewal_s"], 300)
        self.assertEqual(pin["firmware"], "2.3-ha-canonical")
        self.assertNotIn("activation_authorized", raw)


if __name__ == "__main__":
    unittest.main()
