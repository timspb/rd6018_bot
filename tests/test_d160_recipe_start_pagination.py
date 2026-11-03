"""START recipe preview paging never truncates choices or actuates hardware."""
import tempfile
import types
import unittest
from pathlib import Path

from production_bot_ui import _recipe_preview_keyboard, RECIPE_PREVIEW_PAGE_SIZE
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary


def callbacks(app,page):
    markup=_recipe_preview_keyboard(app,"v2_battery_start",page=page)
    return [b.callback_data for row in markup.inline_keyboard for b in row]


class D160RecipePaginationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.catalog=RecipeCatalog(RecipeLibrary(root/"user_recipes",max_voltage_v=15.5,max_current_a=7.2))
        self.native=NativeRecipeDraftLibrary(root/"native_recipe_drafts")
        self.app=types.SimpleNamespace(_user_recipe_catalog=self.catalog)
        for i in range(27):
            self.catalog.library.save({"id":f"r{i:02d}","version":1,
                "steps":[{"action":"set","params":{"voltage_v":14.6,"current_a":1},
                    "until":{"after_seconds":120}}]})
        for i in range(3):
            self.native.save(f"n{i}",1,{"schema":1,"execution_kind":"native_authority",
                "base_recipe_id":"native_efb_normal","overrides":{}})

    def test_all_30_options_reachable_across_three_pages(self):
        choices=set()
        for page in range(3):
            page_data=callbacks(self.app,page)
            choice=[x for x in page_data if x.startswith(("v2_recipe_pick:","v2_native_pick:"))]
            self.assertLessEqual(len(choice),RECIPE_PREVIEW_PAGE_SIZE)
            self.assertIn("v2_battery_start",page_data)
            choices.update(choice)
            self.assertTrue(all(len(x.encode("utf-8"))<=64 for x in page_data))
        self.assertEqual(len(choices),30)
        self.assertIn("v2_recipe_pick:r26:1",choices)
        self.assertIn("v2_native_pick:n2:1",choices)

    def test_navigation_controls_and_page_clamping(self):
        first=callbacks(self.app,0)
        middle=callbacks(self.app,1)
        last=callbacks(self.app,2)
        self.assertIn("v2_recipe_page:1",first)
        self.assertNotIn("v2_recipe_page:-1",first)
        self.assertIn("v2_recipe_page:0",middle)
        self.assertIn("v2_recipe_page:2",middle)
        self.assertNotIn("v2_recipe_page:3",last)
        self.assertEqual(callbacks(self.app,999),last)
        self.assertEqual(callbacks(self.app,-999),first)

    def test_archived_recipe_stays_hidden_from_all_pages(self):
        self.catalog.archive("r26")
        all_pages=[callbacks(self.app,p) for p in range(3)]
        self.assertFalse(any("v2_recipe_pick:r26:1" in row for row in all_pages))
        self.assertEqual(self.catalog.library.load("r26",1).version,1)


if __name__=="__main__":
    unittest.main()
