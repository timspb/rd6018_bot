"""PC local bridge and Telegram callbacks on the same explicit scratch libraries.

No node104, hardware connection, cloud copy, or production Telegram.
"""
from __future__ import annotations

from copy import deepcopy
import unittest

from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.ui.telegram.recipes import install_recipe_catalog_commands
from test_recipe_real_callback_chain import _App, _Call
from test_recipe_studio_local_bridge import TestStudioBridge, STEP, NATIVE


def button_data(call):
    return [button.callback_data
            for _, kwargs in call.message.sent
            for row in kwargs.get("reply_markup").inline_keyboard
            for button in row]


class SharedLibraryPCAndTelegramTests(TestStudioBridge):
    """Use the real authenticated localhost HTTP API and real Telegram callbacks."""

    def setUp(self):
        super().setUp()
        self.catalog = RecipeCatalog(self.server.store("step"))
        self.native_drafts = self.server.store("native")
        self.app = _App()
        install_recipe_catalog_commands(self.app, catalog=self.catalog,
                                        native_drafts=self.native_drafts)
        self.callbacks = {handler.callback.__name__: handler.callback
                          for handler in self.app.router.callback_query.handlers}

    def call(self, handler_name, data):
        call = _Call(data)
        import asyncio
        asyncio.run(self.callbacks[handler_name](call))
        return call

    def test_telegram_quick_recipe_is_immediately_usable_in_pc_studio_and_virtual_runner(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        from tools.rd6018_recipe_scenario import simulate_recipe
        handlers = {item.callback.__name__:item.callback
                    for item in self.app.router.message.handlers}
        self.assertIn("_quick_recipe",handlers)
        msg=_Message()
        msg.text="/recipe_quick field_charge 14,6 1,5 0,1"
        asyncio.run(handlers["_quick_recipe"](msg))
        self.assertIn("field_charge",msg.sent[-1][0])
        messages={item.callback.__name__:item.callback
                  for item in self.app.router.message.handlers}
        display=_Message()
        display.text="/recipes"
        asyncio.run(messages["_recipes"](display))
        self.assertIn("/recipe_quick",display.sent[-1][0])
        show=_Message()
        show.text="/recipe_show field_charge 1"
        asyncio.run(messages["_show"](show))
        self.assertIn("SET",show.sent[-1][0])
        self.assertIn("14.6",show.sent[-1][0])
        self.assertIn("OFF",show.sent[-1][0])
        self.assertNotIn("\"action\"",show.sent[-1][0])
        self.assertIn("OFF",msg.sent[-1][0])
        recipe=self.catalog.library.load("field_charge",1)
        self.assertEqual(recipe.steps[0]["params"],
                         {"voltage_v":14.6,"current_a":1.5})
        self.assertEqual(recipe.steps[0]["until"],{"after_seconds":6.0})
        self.assertEqual(recipe.steps[1]["action"],"off")
        code,output=self.request("POST","/api/load",{
            "kind":"step","id":"field_charge","version":1})
        self.assertEqual(code,200,output)
        self.assertEqual(output["recipe"]["steps"],list(recipe.steps))
        self.assertFalse(output["physical_start_authorized"])
        callback=self.call("show_recipe","recipes:view:field_charge:1")
        self.assertTrue(callback.message.sent)
        self.assertIn("field_charge",callback.message.sent[-1][0])
        report=asyncio.run(simulate_recipe(recipe,horizon_s=16,tick_s=2))
        self.assertTrue(report["completed"],report["reason"])
        self.assertFalse(report["physical_actuation"])
        self.assertIn("off",[x["event"] for x in report["events"]])
        # Creation is not a START request, and the same immutable name cannot
        # silently overwrite the operator's physical limits.
        duplicate=_Message()
        duplicate.text=msg.text
        asyncio.run(handlers["_quick_recipe"](duplicate))
        self.assertEqual(self.catalog.library.versions("field_charge"),(1,))
        self.assertIn("recipe_name_already_exists",duplicate.sent[-1][0])

    def test_quick_recipe_without_any_internal_id_still_appears_in_pc_catalog(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        handler=next(item.callback for item in self.app.router.message.handlers
                     if item.callback.__name__=="_quick_recipe")
        msg=_Message()
        msg.text="/recipe_quick 14.3 1.2 0.1"
        asyncio.run(handler(msg))
        names=self.catalog.list_recipes()
        self.assertEqual(len(names),1)
        self.assertTrue(names[0].startswith("quick_"))
        self.assertEqual(self.catalog.library.load(names[0],1).steps[0]["params"],
                         {"voltage_v":14.3,"current_a":1.2})
        status,data=self.request("POST","/api/list",{"kind":"step"})
        self.assertEqual(status,200)
        self.assertEqual(data["items"][0]["id"],names[0])

    def test_telegram_quick_recipe_rejects_unsupported_limits_without_partial_files(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        handler=next(item.callback for item in self.app.router.message.handlers
                     if item.callback.__name__=="_quick_recipe")
        for text in (
            "/recipe_quick bad1 99 1 5",
            "/recipe_quick bad2 14.5 inf 5",
            "/recipe_quick bad3 14.5 2 0",
            "/recipe_quick bad4 14.5 2 15000",
            "/recipe_quick ../bad5 14.5 2 5",
            "/recipe_quick bad6 14.5 2",
        ):
            with self.subTest(text=text):
                msg=_Message()
                msg.text=text
                asyncio.run(handler(msg))
                self.assertEqual(self.catalog.list_recipes(),())
                self.assertTrue(msg.sent)

    def test_pc_editor_and_telegram_cycle_generate_identical_recipe_digest(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        from test_recipe_studio_timed_cycle_pc import run_editor
        from runtime.charge.programs.recipe_schema import parse_recipe
        handler = next(item.callback for item in self.app.router.message.handlers
                       if item.callback.__name__ == "_cycle_recipe")
        msg = _Message()
        msg.text = "/recipe_cycle parity_lab 14.2 1.1 0.1 0.2 2"
        asyncio.run(handler(msg))
        telegram = self.catalog.library.load("parity_lab", 1)
        visual = run_editor({
            "cycleVoltage": "14.2", "cycleCurrent": "1.1",
            "cycleOnMinutes": "0.1", "cycleRestMinutes": "0.2",
            "cycleCount": "2",
        })["recipe"]
        visual["id"] = "parity_lab"
        pc = parse_recipe(visual, max_voltage_v=15.5, max_current_a=7.2)
        self.assertEqual(pc.digest, telegram.digest)
        self.assertEqual(pc.steps, telegram.steps)

    def test_cycle_created_without_json_is_pc_visible_and_runs_virtual_off_rest(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        from tools.rd6018_recipe_scenario import simulate_recipe
        handlers = {item.callback.__name__: item.callback
                    for item in self.app.router.message.handlers}
        self.assertIn("_cycle_recipe", handlers)
        menu = _Message()
        menu.text = "/recipes"
        asyncio.run(handlers["_recipes"](menu))
        self.assertIn("/recipe_cycle", menu.sent[-1][0])
        msg = _Message()
        msg.text = "/recipe_cycle 14.2 1.1 0.1 0.1 2"
        asyncio.run(handlers["_cycle_recipe"](msg))
        self.assertIn("2x", msg.sent[-1][0])
        recipes = self.catalog.list_recipes()
        self.assertEqual(len(recipes), 1)
        self.assertTrue(recipes[0].startswith("cycle_"))
        recipe = self.catalog.library.load(recipes[0], 1)
        self.assertEqual(len(recipe.steps), 6)
        self.assertEqual([x["action"] for x in recipe.steps],
                         ["set", "off", "wait", "set", "off", "wait"])
        code, result = self.request("POST", "/api/load", {
            "kind": "step", "id": recipe.recipe_id, "version": 1})
        self.assertEqual(code, 200, result)
        self.assertEqual(result["recipe"]["steps"], list(recipe.steps))
        self.assertFalse(result["physical_start_authorized"])
        report = asyncio.run(simulate_recipe(recipe, horizon_s=50, tick_s=2))
        self.assertTrue(report["completed"], report["reason"])
        self.assertFalse(report["physical_actuation"])
        events = [event["event"] for event in report["events"]]
        # A real virtual START owner performs each SET and verified OFF;
        # the wait period does not issue SET and cannot inherit output ON.
        self.assertGreaterEqual(events.count("off"), 2)
        self.assertEqual(events.count("set"), 2)
        self.assertFalse(report["samples"][-1]["output_on"])

    def test_cycle_rest_link_loss_blocks_second_on_in_existing_virtual_owner(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        from tools.rd6018_recipe_scenario import Fault, simulate_recipe
        handler = next(item.callback for item in self.app.router.message.handlers
                       if item.callback.__name__ == "_cycle_recipe")
        msg = _Message()
        msg.text = "/recipe_cycle field_cycles 14.2 1.1 0.1 0.6 2"
        asyncio.run(handler(msg))
        recipe = self.catalog.library.load("field_cycles", 1)
        for fault in (Fault(10., "native_disconnect"),
                      Fault(10., "native_freeze")):
            with self.subTest(fault=fault):
                report = asyncio.run(simulate_recipe(
                    recipe, horizon_s=100, tick_s=2, faults=(fault,)))
                self.assertFalse(report["completed"])
                self.assertNotEqual(report["reason"], "recipe_completed")
                events = [entry["event"] for entry in report["events"]]
                self.assertLessEqual(events.count("set"), 1)
                self.assertFalse(report["physical_actuation"])

    def test_cycle_excessive_or_invalid_repeats_rejected_before_publication(self):
        import asyncio
        from test_recipe_real_callback_chain import _Message
        handler = next(item.callback for item in self.app.router.message.handlers
                       if item.callback.__name__ == "_cycle_recipe")
        cases = (
            "/recipe_cycle 14.0 1.0 1 1 0",
            "/recipe_cycle 14.0 1.0 1 1 21",
            "/recipe_cycle 14.0 1.0 1 1 1.1",
            "/recipe_cycle 14.0 1.0 1 1 -1",
            "/recipe_cycle 14.0 1.0 1 1 inf",
            "/recipe_cycle 14.0 1.0 1 1 100000000",
            "/recipe_cycle 14.0 1.0 inf 1 2",
            "/recipe_cycle 99 1.0 1 1 2",
            "/recipe_cycle 14.0 1.0 10080 1 2",
            "/recipe_cycle 14.0 1.0 1 1",
        )
        for command in cases:
            with self.subTest(command=command):
                msg = _Message()
                msg.text = command
                asyncio.run(handler(msg))
                self.assertEqual(self.catalog.list_recipes(), ())
                self.assertTrue(msg.sent)

    def test_pc_step_save_telegram_history_and_archive_are_same_files(self):
        status, saved = self.request("POST", "/api/save",
                                     {"kind": "step", "recipe": STEP})
        self.assertEqual(status, 200, saved)
        first = self.server.store("step").load("test_step", 1)
        view = self.call("show_recipe", "recipes:view:test_step:1")
        self.assertIn("test_step", view.message.sent[0][0])
        revised = deepcopy(STEP)
        revised["version"] = 2
        revised["steps"][0]["params"]["voltage_v"] = 14.8
        self.assertEqual(self.request("POST", "/api/save",
                         {"kind": "step", "recipe": revised})[0], 200)
        history = self.call("recipe_history", "recipes:history:test_step:0")
        self.assertIn("recipes:view:test_step:2", button_data(history))
        self.assertEqual(self.server.store("step").load("test_step", 1), first)
        self.assertEqual(self.server.store("step").versions("test_step"), (1, 2))
        status, _ = self.request("POST", "/api/archive",
                                 {"kind": "step", "id": "test_step"})
        self.assertEqual(status, 200)
        listing = self.request("POST", "/api/list", {"kind": "step"})[1]
        self.assertTrue(listing["items"][0]["archived"])
        old = self.call("show_recipe", "recipes:view:test_step:1")
        self.assertTrue(old.message.sent)
        self.assertEqual(self.request("POST", "/api/save",
                         {"kind": "step", "recipe": dict(STEP, version=3)})[0], 422)

    def test_pc_native_save_telegram_button_edit_pc_reload_stale(self):
        status, saved = self.request("POST", "/api/save",
                                     {"kind": "native", "recipe": NATIVE})
        self.assertEqual(status, 200, saved)
        list_call = self.call("native_draft_list", "recipes:nd:list")
        self.assertIn("recipes:nd:view:test_native:1", button_data(list_call))
        view = self.call("native_draft_view", "recipes:nd:view:test_native:1")
        self.assertIn("recipes:nd:edit:test_native:1:0", button_data(view))
        edit = self.call("native_draft_edit", "recipes:nd:edit:test_native:1:0")
        adjust = next(data for data in button_data(edit)
                      if data.startswith("recipes:nd:adjust:") and data.endswith(":up"))
        self.assertTrue(all(len(data.encode("utf-8")) <= 64
                            for data in button_data(edit)))
        result = self.call("native_draft_adjust", adjust)
        self.assertEqual(len(result.acks), 1)
        self.assertEqual(self.native_drafts.versions("test_native"), (1, 2))
        status, loaded = self.request("POST", "/api/load",
                                      {"kind": "native", "id": "test_native", "version": 2})
        self.assertEqual(status, 200, loaded)
        self.assertTrue(loaded["recipe"]["draft"]["overrides"])
        self.assertEqual(loaded["recipe"]["version"], 2)
        self.assertFalse(loaded["physical_start_authorized"])
        self.assertEqual(self.native_drafts.load("test_native", 1).overrides, ())
        stale = self.request("POST", "/api/save",
                             {"kind": "native", "recipe": dict(NATIVE, version=2)})
        self.assertEqual(stale[0], 422)
        status, _ = self.request("POST", "/api/archive",
                                 {"kind": "native", "id": "test_native"})
        self.assertEqual(status, 200)
        blocked = self.call("native_draft_edit", "recipes:nd:edit:test_native:2:0")
        self.assertTrue(blocked.acks[0][1]["show_alert"])
        listing = self.request("POST", "/api/list", {"kind": "native"})[1]
        self.assertTrue(listing["items"][0]["archived"])

    def test_rejected_native_bad_override_never_appears_in_telegram(self):
        bad = deepcopy(NATIVE)
        bad["draft"]["overrides"] = {"charge.main.efb_voltage_v": 99.0}
        status, _ = self.request("POST", "/api/save", {"kind": "native", "recipe": bad})
        self.assertEqual(status, 422)
        self.assertEqual(self.native_drafts.list_drafts(), ())
        empty = self.call("native_draft_list", "recipes:nd:list")
        self.assertNotIn("recipes:nd:view:test_native:1", button_data(empty))


if __name__ == "__main__":
    unittest.main()
