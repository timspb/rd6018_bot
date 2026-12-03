"""Battery-specific D34 programme browser from original immutable library.

Only discovery and pending START selection; no second actuator or runner.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.ui.telegram.research_program_catalog import (
    published_for_battery,page_for_battery,
    program_for_token,program_selection_token)
from runtime.ui.telegram.research_program_browser import browser_page
from runtime.ui.telegram.start_recipe_selection_buttons import _recipe_preview_keyboard


def simple_doc(name,battery):
    return dict(
        id=name,version=1,battery_id=battery,purpose="routine",
        limits=dict(max_total_s=500.,max_transitions=3),
        stages=[
            dict(id="diagnose",operation="diagnostics",limits=dict(max_s=30.)),
            dict(id="review",operation="analysis",limits=dict(max_s=30.)),
            dict(id="disposition",operation="disposition",limits=dict(max_s=20.)),
        ],
    )


class BrowserTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home=Path(self.temp.name)
        self.catalog=RecipeCatalog(RecipeLibrary(
            home/"user_recipes",max_voltage_v=15.5,max_current_a=7.2))
        store=ResearchProgramLibrary(
            self.catalog.library,
            NativeRecipeDraftLibrary(home/"native_recipe_drafts"))
        for index in range(14):
            store.save(simple_doc(f"battery_program_{index:02d}","battery-a"))
        for index in range(3):
            store.save(simple_doc(f"other_{index:02d}","battery-b"))

    def test_all_relevant_programs_discoverable_across_unbounded_pages(self):
        all_programs=published_for_battery(self.catalog,"battery-a")
        self.assertEqual(len(all_programs),14)
        self.assertFalse(any(x.battery_id!="battery-a" for x in all_programs))
        pages=[]
        for page in range(3):
            items,actual,total=page_for_battery(all_programs,page)
            self.assertEqual((actual,total),(page,3))
            pages.extend(p.program_id for p in items)
        self.assertEqual(tuple(pages),tuple(p.program_id for p in all_programs))
        self.assertEqual(page_for_battery(all_programs,999)[1],2)

    def test_one_preview_button_not_multiple_unrelated_programs(self):
        app=SimpleNamespace(_user_recipe_catalog=self.catalog)
        callbacks=[b.callback_data for row in
                   _recipe_preview_keyboard(app,"v2_battery_start").inline_keyboard
                   for b in row]
        self.assertEqual(callbacks.count("v2_research_list:0"),1)
        self.assertFalse(any(x.startswith("v2_research_pick:")
                             for x in callbacks))
        self.assertEqual(callbacks[0],"v2_battery_start")

    def test_page_contains_only_original_known_start_selection_callbacks(self):
        text,markup=browser_page(self.catalog,"battery-a",page=1)
        callbacks=[b.callback_data for row in markup.inline_keyboard for b in row]
        self.assertIn("Страница 2/3",text)
        self.assertEqual(len([x for x in callbacks
                              if x.startswith("v2_research_pick_id:")]),6)
        self.assertIn("v2_research_list:0",callbacks)
        self.assertIn("v2_research_list:2",callbacks)
        self.assertTrue(all(len(item.encode("utf-8"))<=64 for item in callbacks))
        self.assertNotIn("other_00",text)

    def test_preview_opens_empty_catalogue_for_first_reviewed_publication(self):
        app=SimpleNamespace(_user_recipe_catalog=self.catalog)
        ours=[b.callback_data for row in
              _recipe_preview_keyboard(
                  app,"v2_battery_start",battery_id="battery-a").inline_keyboard
              for b in row]
        not_yet=[b.callback_data for row in
              _recipe_preview_keyboard(
                  app,"v2_battery_start",battery_id="battery-c").inline_keyboard
              for b in row]
        self.assertIn("v2_research_list:0",ours)
        # D34.33 publishes from the current real manufacturer review only
        # AFTER opening the existing battery-specific browser.
        self.assertIn("v2_research_list:0",not_yet)
        body,_=browser_page(self.catalog,"battery-c")
        self.assertIn("нет опубликованных составных программ",body)
        self.assertFalse(published_for_battery(self.catalog,"battery-c"))

    def test_other_battery_has_own_pinned_programmes(self):
        ours=published_for_battery(self.catalog,"battery-b")
        self.assertEqual(len(ours),3)
        text,markup=browser_page(self.catalog,"battery-b")
        self.assertIn("3 сохранено",text)
        self.assertTrue(any("other_00" in item.text
                            for row in markup.inline_keyboard for item in row))

    def test_pinned_historical_revision_is_not_hidden_by_latest_version(self):
        library=ResearchProgramLibrary(
            self.catalog.library,
            NativeRecipeDraftLibrary(Path(self.temp.name)/"native_recipe_drafts"))
        historical=simple_doc("battery_program_00","battery-a")
        historical["version"]=2
        library.save(historical)
        available=published_for_battery(self.catalog,"battery-a")
        pair=[item.version for item in available
              if item.program_id=="battery_program_00"]
        self.assertEqual(pair,[1,2])
        self.assertNotEqual(
            program_selection_token("battery_program_00",1),
            program_selection_token("battery_program_00",2))
        self.assertEqual(
            program_for_token(self.catalog,"battery-a",
                program_selection_token("battery_program_00",1)).version,1)

    def test_long_published_id_is_selectable_without_tg_callback_limit(self):
        library=ResearchProgramLibrary(
            self.catalog.library,
            NativeRecipeDraftLibrary(Path(self.temp.name)/"native_recipe_drafts"))
        name="very_long_program_"+("a"*55)
        self.assertLessEqual(len(name),80)
        library.save(simple_doc(name,"battery-a"))
        text,markup=browser_page(self.catalog,"battery-a",page=2)
        callbacks=[b.callback_data for row in markup.inline_keyboard
                   for b in row if b.callback_data.startswith("v2_research_pick_id:")]
        token=program_selection_token(name,1)
        self.assertIn("v2_research_pick_id:"+token,callbacks)
        self.assertTrue(all(len(item.encode("utf-8"))<=64 for item in callbacks))
        record=program_for_token(self.catalog,"battery-a",token)
        self.assertEqual((record.program_id,record.version),(name,1))
        self.assertIsNone(program_for_token(self.catalog,"battery-b",token))
        self.assertIsNone(program_for_token(self.catalog,"battery-a","nope"))

    def test_no_programmes_never_imply_hardware_start(self):
        text,markup=browser_page(self.catalog,"battery-c")
        self.assertIn("нет опубликованных",text)
        self.assertFalse(any(button.callback_data.startswith("v2_research_pick")
                             for row in markup.inline_keyboard for button in row))
        self.assertEqual(page_for_battery((),0),((),0,0))


if __name__=="__main__":
    import unittest
    unittest.main()
