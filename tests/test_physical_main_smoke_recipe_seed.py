RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import tempfile
import unittest
from pathlib import Path

from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from tools.physical_main_smoke_recipe_seed import install_fixed_native_recipe
from physical_test_control_main_smoke import RECIPE_SHA256, RECIPE_NAME


class MainSmokeSeedTests(unittest.TestCase):
    def test_installs_exact_recipe_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(install_fixed_native_recipe(root), RECIPE_SHA256)
            first = (root / RECIPE_NAME / "v1.json").read_bytes()
            self.assertEqual(install_fixed_native_recipe(root), RECIPE_SHA256)
            self.assertEqual(first, (root / RECIPE_NAME / "v1.json").read_bytes())

    def test_existing_untrusted_recipe_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            library = NativeRecipeDraftLibrary(root)
            library.save(RECIPE_NAME, 1, {
                "schema": 1, "execution_kind": "native_authority",
                "base_recipe_id": "native_ca_ca_normal",
                "overrides": {"charge.main.current_c_rate": 0.10},
            })
            before = (root / RECIPE_NAME / "v1.json").read_bytes()
            with self.assertRaisesRegex(RuntimeError, "differs"):
                install_fixed_native_recipe(root)
            self.assertEqual(before, (root / RECIPE_NAME / "v1.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
