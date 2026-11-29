"""Step identity survives the canonical writer; restore never falls into native MAIN."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from production_controller import create_production_charge_host
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.step_session_identity import (
    SESSION_KEY,bind_step_session,read_step_session,
)
from runtime.charge.session_atomic import complete_session_document
from application.charge_session_tick import run_charge_session_tick
from pb_domain import ChargeIntent


def fixture():
    host=create_production_charge_host(object())
    host.configure_recovery_context(battery_id="synthetic-battery",intent=ChargeIntent.NORMAL)
    host.start("EFB",72)
    recipe=parse_recipe({"id":"test","version":1,"steps":[
        {"action":"set","params":{"voltage_v":14.5,"current_a":1.},
         "until":{"after_seconds":30}}]},max_voltage_v=15.5,max_current_a=7.2)
    host._step_recipe_session_identity=bind_step_session(host,recipe)
    return host,recipe


class StepIdentityTests(unittest.TestCase):
    def test_canonical_snapshot_and_no_automatic_restore(self):
        host,recipe=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/"session.json")
            with patch("charge_controller.SESSION_FILE",path):
                host._save_session(14.5,1.,0.)
                document=json.loads(Path(path).read_text(encoding="utf-8"))
                self.assertEqual(read_step_session(document),host._step_recipe_session_identity)
                fresh=create_production_charge_host(object())
                stage=fresh.current_stage
                ok,reason=fresh.try_restore_session(14.5,0.,0.,output_is_on=False)
                self.assertFalse(ok)
                self.assertIn("Step recipe session requires",reason)
                self.assertEqual(fresh.current_stage,stage)
                document[SESSION_KEY]["battery_id"]="wrong"
                Path(path).write_text(json.dumps(document),encoding="utf-8")
                ok,reason=fresh.try_restore_session(14.5,0.,0.,output_is_on=False)
                self.assertFalse(ok)
                self.assertIn("binding invalid",reason)
                self.assertEqual(fresh.current_stage,stage)

    def test_same_session_cannot_drop_or_replace_selection(self):
        host,recipe=fixture()
        first=complete_session_document(host,{"stage":host.STAGE_MAIN},previous={},now_s=100.)
        selection=host._step_recipe_session_identity
        for changed in (None,replace(selection,version=2)):
            host._step_recipe_session_identity=changed
            with self.assertRaises(ValueError):
                complete_session_document(host,{"stage":host.STAGE_MAIN},previous=first,now_s=101.)


class LostBindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_lost_binding_never_dispatches_native(self):
        host,_=fixture()
        host._existing_recipe_execution_binding=None
        with patch("application.charge_session_tick._run_charge_session_tick_body",
                   side_effect=AssertionError("native fallback")):
            actions=await run_charge_session_tick(host,14.5,1.,25.,True,0.,True)
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on",actions)
        self.assertEqual(actions["log_event"],"RECIPE_STOP | DATA_INVALID")

    async def test_mutated_recipe_body_cannot_reuse_cached_digest(self):
        host,recipe=fixture()
        from application.recipe_existing_session import ExistingRecipeBinding
        from application.recipe_session_lifecycle import RecipeSession
        from application.recipe_execution_adapter import RecipeExecutionIdentity
        from application.execution_intent.models import SafetyContext
        host._existing_recipe_execution_binding=ExistingRecipeBinding(
            RecipeSession(recipe,RecipeExecutionIdentity(host._v2_trace_session_id,"trace")),
            object(),SafetyContext(),15.5,"unused")
        recipe.steps[0]["params"]["voltage_v"]=14.9
        actions=await run_charge_session_tick(host,14.5,1.,25.,True,0.,True)
        self.assertTrue(actions["turn_off"])
        self.assertEqual(actions["log_event"],"RECIPE_STOP | DATA_INVALID")
