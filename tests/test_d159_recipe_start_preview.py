"""Real START preview construction, using isolated durable recipe stores."""
import tempfile
import types
import unittest
from pathlib import Path
from production_bot_ui import _recipe_preview_keyboard
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary


def recipe(name, version, voltage=14.6):
    return {"id": name, "version":version, "steps":[
        {"action":"set","params":{"voltage_v":voltage,"current_a":1.0},
         "until":{"after_seconds":120}}]}


class D159RecipePreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.catalog=RecipeCatalog(RecipeLibrary(
            root/"user_recipes", max_voltage_v=15.5,max_current_a=7.2))
        self.native=NativeRecipeDraftLibrary(root/"native_recipe_drafts")
        self.app=types.SimpleNamespace(_user_recipe_catalog=self.catalog)

    def callbacks(self):
        return [b.callback_data for row in _recipe_preview_keyboard(
            self.app,"v2_battery_start").inline_keyboard for b in row]

    def test_user_version_picker_selects_newest_immutable_version(self):
        self.catalog.library.save(recipe("trial",1))
        self.catalog.library.save(recipe("trial",2,14.7))
        buttons=self.callbacks()
        self.assertIn("v2_recipe_pick:trial:2",buttons)
        self.assertNotIn("v2_recipe_pick:trial:1",buttons)
        self.assertIn("v2_battery_start",buttons)

    def test_archive_hides_choice_without_removing_saved_versions(self):
        self.catalog.library.save(recipe("trial",1))
        self.catalog.archive("trial")
        buttons=self.callbacks()
        self.assertFalse(any(c.startswith("v2_recipe_pick:trial:") for c in buttons))
        self.assertIsNotNone(self.catalog.library.load("trial",1))

    def test_native_copy_and_user_recipe_both_visible_and_bounded(self):
        self.catalog.library.save(recipe("trial",1))
        self.native.save("my_efb",1,{
            "schema":1,"execution_kind":"native_authority",
            "base_recipe_id":"native_efb_normal","overrides":{}})
        callbacks=self.callbacks()
        self.assertIn("v2_recipe_pick:trial:1",callbacks)
        self.assertIn("v2_native_pick:my_efb:1",callbacks)
        self.assertTrue(all(len(c.encode("utf8"))<=64 for c in callbacks))

    def test_missing_library_offers_create_without_disabling_regular_start(self):
        callbacks=self.callbacks()
        self.assertIn("recipes:create",callbacks)
        self.assertIn("v2_battery_start",callbacks)


if __name__=="__main__":
    unittest.main()
