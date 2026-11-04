"""The D190 observed candidate profile is a read-only draft, never authorization."""
import hashlib
import json
import unittest
from pathlib import Path

from tools.node104_d124_release_profile import load_software_release_profile
from tools.node104_release_admission import classify

PROFILE = Path(__file__).resolve().parents[1] / "docs/operations/evidence/D190_D166_TO_D189_PROFILE_DRAFT.json"
OLD = "48bae75219a586f2d3a91b530dadbfeadcb9eb2a"
NEW = "fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75"
D137_COMPOSITE = "9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347"


class D190ProfileTests(unittest.TestCase):
    def test_exact_observed_successor_profile_is_validated_by_existing_loader(self):
        pinned, preimage, record = load_software_release_profile(PROFILE)
        self.assertEqual(pinned.old_source_sha, OLD)
        self.assertEqual(pinned.source_sha, NEW)
        self.assertEqual(preimage, D137_COMPOSITE)
        self.assertEqual(record["schema"], 2)
        self.assertEqual(record["mode"], "python_control_change")
        self.assertEqual(pinned.python, "3.11")
        self.assertEqual(pinned.firmware, "2.3-ha-canonical")
        self.assertEqual(pinned.edge_lease_ttl_s, 900)
        self.assertEqual(pinned.edge_renewal_s, 300)
        self.assertEqual(len(record["changed_paths"]), 54)
        admission = classify(record["changed_paths"])
        self.assertEqual(admission.classification, "python_control_change")
        self.assertTrue(admission.requires_fresh_native_off)
        self.assertEqual(admission.changed_firmware_paths, ())

    def test_profile_has_exact_stage_and_deployed_source_pins(self):
        raw = json.loads(PROFILE.read_text(encoding="utf-8"))
        pin = raw["pin"]
        self.assertEqual(pin["source_archive_sha256"],
                         "461d82d155133f530038d9e1b1e071aeaa128324822b7e11d8b7aff858b1b2e4")
        self.assertEqual(pin["staging_manifest_sha256"],
                         "58d0a3c1655abf51d760c1c3642ff17fcfc21572f92b13dad7740d30c5b2a0a8")
        self.assertEqual(pin["service_environment_sha256"],
                         "374d4b0decee7d04d0f4358bdcb30a58737c5edd2d3f743cc65d10e56dabc6b3")
        self.assertEqual(pin["systemd_unit_sha256"],
                         "74146a925d8c80a6a240f78877e76e060e674f6928f748db43891e7ff1b0e068")
        self.assertEqual(raw["proof_collector_sha256"],
                         "1127e9e3ba52a43ca97ddd8501ea4ac9a52887e708d725fd1299fd22d15a2398")
        self.assertNotIn("activation_authorized", raw)
        self.assertEqual(raw["preimage_inventory_sha256"], D137_COMPOSITE)

    def test_tampered_profile_rejected_by_existing_schema(self):
        import tempfile
        raw = json.loads(PROFILE.read_text())
        raw["pin"]["edge_lease_ttl_s"] = 123
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "profile.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_software_release_profile(path)


if __name__ == "__main__":
    unittest.main()
