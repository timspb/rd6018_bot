"""New MAIN 1A acceptance control authority must retain D124 admission."""
RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import unittest
from tools.node104_release_admission import classify


class MainSmokeReleaseAdmissionTests(unittest.TestCase):
    def test_smoke_owner_and_off_supervisor_are_control_changes(self):
        paths = [
            "physical_test_control_main_smoke.py",
            "tools/physical_main_smoke_watchdog_server.py",
            "tools/physical_main_smoke_stop_post.py",
        ]
        result = classify(paths, software_only_transaction=True)
        self.assertEqual(result.classification, "python_control_change")
        self.assertEqual(set(result.changed_control_paths), set(paths))
        self.assertTrue(result.requires_targeted_control_validation)
        self.assertTrue(result.requires_fresh_native_off)
        self.assertFalse(result.requires_repeat_all_physical_cases)


if __name__ == "__main__":
    unittest.main()
