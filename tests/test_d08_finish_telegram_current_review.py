"""Production FINISH selector and PC immutable recipe share current exact model.

Synthetic-only manufacturer procedure, real ephemeral battery SQLite and
existing Telegram/PC Studio routes. Hardware START must remain HOLD.
"""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import asyncio
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry, upsert_battery, get_battery,
    record_service_review, latest_service_review,
)
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence, FunctionalAssessment,
)
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from tests.test_d08_manufacturer_finish_review import review
from tests.test_d08_manufacturer_finish_program import program
from runtime.ui.telegram import battery_selection
from test_recipe_real_callback_chain import _Message
from test_recipe_studio_local_bridge import TestStudioBridge
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.ui.telegram.recipes import install_recipe_catalog_commands
from test_recipe_real_callback_chain import _App


class ActualFinishTelegramSelectionTests(TestStudioBridge):
    def setUp(self):
        super().setUp()
        asyncio.run(database.close_db())
        self.dbtmp=tempfile.TemporaryDirectory()
        self.before_db=database.DB_PATH
        database.DB_PATH=str(Path(self.dbtmp.name)/"finite_finish.db")
        asyncio.run(init_battery_registry())
        from pb_domain import BatteryIdentity,BatteryChemistry
        self.battery=BatteryIdentity(
            "reviewed-synthetic-finish",BatteryChemistry.CA_CA,72.,
            "Synthetic Maker","Model-77")
        asyncio.run(upsert_battery(self.battery,updated_at=100.))
        self.catalog=RecipeCatalog(self.server.store("step"))
        self.app=_App()
        install_recipe_catalog_commands(
            self.app,catalog=self.catalog,
            native_drafts=self.server.store("native"))
        self.handler=next(
            entry.callback for entry in self.app.router.message.handlers
            if entry.callback.__name__=="_finish_recipe")
        self.user_id=170733
        self.old_selected=battery_selection._selected_battery.get(self.user_id)
        battery_selection._selected_battery[self.user_id]=asyncio.run(
            get_battery(self.battery.battery_id))

    def tearDown(self):
        if self.old_selected is None:
            battery_selection._selected_battery.pop(self.user_id,None)
        else:
            battery_selection._selected_battery[self.user_id]=self.old_selected
        asyncio.run(database.close_db())
        database.DB_PATH=self.before_db
        self.dbtmp.cleanup()
        super().tearDown()

    def reviewed(self,*,danger=False,model=None):
        value=replace(review(FinishRequirement.SEPARATE_FINISH_REQUIRED),
                      program=program())
        if model is not None:
            value=replace(value,model=model)
        return asyncio.run(record_service_review(
            self.battery.battery_id,intent=ChargeIntent.NORMAL,
            recipe_scope="default",reviewed_at=500.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                dangerous_defect=danger,defect_reference="synthetic:reviewed-safety",
                manufacturer_finish_review=value)))

    def send(self):
        message=_Message()
        message.text="/recipe_finish"
        message.from_user=SimpleNamespace(id=self.user_id)
        asyncio.run(self.handler(message))
        return message.sent

    def test_exact_current_review_produces_shared_pc_telegram_finish_template(self):
        self.reviewed()
        sent=self.send()
        self.assertIn("PHYSICAL START: HOLD",sent[0][0])
        names=self.catalog.list_recipes()
        self.assertEqual(len(names),1)
        self.assertTrue(names[0].startswith("finish_"))
        recipe=self.catalog.library.load(names[0],1)
        self.assertEqual(recipe.steps[0]["action"],"set")
        self.assertEqual(recipe.steps[0]["params"],
                         {"voltage_v":14.,"current_a":.5})
        self.assertEqual(recipe.steps[0]["until"],{"current_lte":.25})
        self.assertEqual(recipe.steps[0]["timeout_seconds"],3600.)
        self.assertEqual(recipe.steps[1]["action"],"off")
        status,data=self.request("POST","/api/load",{
            "kind":"step","id":names[0],"version":1})
        self.assertEqual(status,200)
        self.assertEqual(data["recipe"]["steps"],list(recipe.steps))
        self.assertFalse(data["physical_start_authorized"])
        menu=_Message()
        menu.text="/recipes"
        menu.from_user=SimpleNamespace(id=self.user_id)
        handler=next(
            x.callback for x in self.app.router.message.handlers
            if x.callback.__name__=="_recipes")
        asyncio.run(handler(menu))
        self.assertIn("/recipe_finish",menu.sent[-1][0])

    def test_missing_review_and_unknown_danger_never_publish_program(self):
        self.assertIn("not prepared",self.send()[0][0])
        self.assertEqual(self.catalog.list_recipes(),())
        self.reviewed(danger=None)
        self.assertIn("not prepared",self.send()[0][0])
        self.assertEqual(self.catalog.list_recipes(),())

    def test_danger_or_mismatched_model_cannot_prepare_procedure(self):
        self.reviewed(danger=True)
        self.assertIn("not prepared",self.send()[0][0])
        # Current battery registry itself prevents an inconsistent method
        # from being recorded as a model review.
        with self.assertRaisesRegex(ValueError,"manufacturer_finish_battery_model_mismatch"):
            self.reviewed(danger=False,model="Different")
        self.assertIn("not prepared",self.send()[0][0])
        self.assertEqual(self.catalog.list_recipes(),())

    def test_unselected_battery_refuses_without_requesting_id(self):
        battery_selection._selected_battery.pop(self.user_id,None)
        self.assertIn("Select a registered battery",self.send()[0][0])
        self.assertEqual(self.catalog.list_recipes(),())


if __name__=="__main__":
    unittest.main()
