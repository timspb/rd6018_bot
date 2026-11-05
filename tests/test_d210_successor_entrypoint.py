import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import node104_d210_successor_entrypoint as entry


class D210SuccessorTests(unittest.TestCase):
    def test_profile_pins_exact_source_and_old_owner(self):
        p = entry.default_profile()
        pin, preimage = entry.load_pinned_profile(p)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), entry.PROFILE_SHA256)
        self.assertEqual(pin.source_sha, entry.SOURCE_SHA)
        self.assertEqual(pin.old_source_sha, entry.OLD_SOURCE_SHA)
        self.assertEqual(preimage, entry.PREIMAGE_SHA256)
        self.assertEqual(entry.TRANSACTION_SLOT, "d210")
        self.assertNotEqual(entry.TRANSACTION_SLOT, "d144")

    def test_new_owner_is_original_d090_implementation(self):
        owner = entry.build_owner(entry.default_profile())
        self.assertIsInstance(owner, entry.d090.D090Transaction)
        self.assertIsInstance(owner.service, entry.d090.SystemdService)
        self.assertEqual(owner.pinned.source_sha, entry.SOURCE_SHA)
        self.assertTrue(owner.software_release)
        self.assertEqual(owner.preimage_inventory_sha256, entry.PREIMAGE_SHA256)

    def test_profile_edit_refused_before_admission(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "profile.json"
            p.write_bytes(entry.default_profile().read_bytes() + b" ")
            with self.assertRaisesRegex(entry.d090.TransactionError, "digest drift"):
                entry.load_pinned_profile(p)

    def test_profile_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "profile.json"
            p.symlink_to(entry.default_profile())
            with self.assertRaisesRegex(entry.d090.TransactionError, "missing/unsafe"):
                entry.load_pinned_profile(p)

    def test_parser_has_only_existing_actions(self):
        parser = entry.make_parser()
        self.assertEqual(parser.parse_args(["prepare"]).phase, "prepare")
        self.assertEqual(parser.parse_args(["execute"]).phase, "execute")
        self.assertEqual(parser.parse_args(["recover"]).phase, "recover")
        with self.assertRaises(SystemExit):
            parser.parse_args(["activate"])

    def test_prepare_routes_only_through_existing_owner(self):
        owner = entry.build_owner(entry.default_profile())
        with patch.object(entry.d090, "production_host_check"), \
             patch.object(entry, "build_owner", return_value=owner), \
             patch.object(entry, "verify_pinned_observer", return_value=Path("/fake/observer")), \
             patch.object(entry, "prepare_only", return_value={"status":"PREPARE_ONLY_PASS","activation_authorized":False}) as run:
            rc = entry.main(["prepare"])
        self.assertEqual(rc, 0)
        self.assertEqual(run.call_args.kwargs["source_sha"], entry.SOURCE_SHA)
        self.assertEqual(run.call_args.kwargs["preimage_sha256"], entry.PREIMAGE_SHA256)

    def test_execute_uses_one_free_slot_and_existing_owner(self):
        owner = entry.build_owner(entry.default_profile())
        with patch.object(entry.d090, "production_host_check"), \
             patch.object(entry, "build_owner", return_value=owner), \
             patch.object(entry, "verify_pinned_observer", return_value=Path("/fake/observer")), \
             patch.object(entry, "execute_under_owner", return_value={"phase":"COMMITTED"}) as run:
            rc = entry.main(["execute"])
        self.assertEqual(rc, 0)
        self.assertEqual(run.call_args.kwargs["transaction_slot"], entry.TRANSACTION_SLOT)
        self.assertIs(run.call_args.args[0], owner)

    def test_recovery_binds_expected_candidate_identity(self):
        owner = entry.build_owner(entry.default_profile())
        with patch.object(entry.d090, "production_host_check"), \
             patch.object(entry, "build_owner", return_value=owner), \
             patch.object(entry, "verify_pinned_observer", return_value=Path("/fake/observer")), \
             patch.object(entry, "recover_under_owner", return_value={"phase":"RESTORED"}) as run:
            rc = entry.main(["recover"])
        self.assertEqual(rc, 0)
        self.assertEqual(run.call_args.kwargs["expected_candidate_identity_sha256"], entry.CANDIDATE_SHA256)
        self.assertEqual(run.call_args.kwargs["transaction_slot"], entry.TRANSACTION_SLOT)


if __name__ == "__main__":
    unittest.main()
