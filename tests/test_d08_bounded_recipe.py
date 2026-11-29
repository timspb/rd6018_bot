"""D08 REQ-06: bounded sensor step and immutable migration, no live I/O."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from application.charge_session_tick import run_charge_session_tick
from application.execution_intent.models import SafetyContext
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_session_lifecycle import RecipeSession
from application.start_recipe_selection import select_user_recipe_for_start
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_editor import edit_step
from runtime.charge.programs.recipe_engine import RecipeStepStop, StepState, evaluate_step
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.charge.programs.recipe_runner import RunnerState, tick
from runtime.charge.programs.recipe_schema import parse_recipe


def document(timeout=None):
    step = {"action": "set", "params": {"voltage_v": 14.7, "current_a": 1.0},
            "until": {"current_lte": .2}}
    if timeout is not None:
        step["timeout_seconds"] = timeout
    return {"id": "test", "version": 1, "steps": [step,
        {"action": "set", "params": {"voltage_v": 14.8, "current_a": 1.0},
         "until": {"after_seconds": 10}}]}


def recipe(timeout=60):
    return parse_recipe(document(timeout), max_voltage_v=15.5, max_current_a=7.2)


class BoundedRecipeTests(unittest.TestCase):
    def test_legacy_readable_not_startable_and_migration_immutable(self):
        with tempfile.TemporaryDirectory() as root:
            library = RecipeLibrary(root, max_voltage_v=15.5, max_current_a=7.2)
            catalog = RecipeCatalog(library)
            old = library.save(document())
            self.assertFalse(inspect_recipe(old).admissible_structure)
            with self.assertRaisesRegex(ValueError, "timeout_seconds"):
                select_user_recipe_for_start(catalog=catalog, recipe_id="test", version=1)
            new = edit_step(catalog, "test", 1, 0, field="timeout_seconds", value=60)
            self.assertEqual(library.load("test", 1).digest, old.digest)
            self.assertNotEqual(new.digest, old.digest)
            self.assertEqual(select_user_recipe_for_start(catalog=catalog, recipe_id="test", version=2), new)

    def test_timeout_wins_over_sensor_at_boundary(self):
        r = recipe()
        s = StepState(r.digest, 0, 100)
        self.assertFalse(evaluate_step(r, s, now_s=159, measurements={"current": .4}).transitioned)
        self.assertEqual(evaluate_step(r, s, now_s=159, measurements={"current": .1}).state.step_index, 1)
        for measurement in ({"current": .1}, {"current": .4}):
            with self.assertRaisesRegex(RecipeStepStop, "LIMIT_STOP"):
                evaluate_step(r, s, now_s=160, measurements=measurement)
        for measurement in ({}, {"current": float("nan")}, {"current": True}):
            with self.assertRaisesRegex(RecipeStepStop, "DATA_INVALID"):
                evaluate_step(r, s, now_s=120, measurements=measurement)

    def test_bad_budget_rejected(self):
        for value in (0, -1, float("inf"), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                recipe(value)


class BoundedRecipeContainmentTests(unittest.IsolatedAsyncioTestCase):
    def host(self):
        r = recipe()
        session = RecipeSession(r, RecipeExecutionIdentity("session","trace"))
        binding = ExistingRecipeBinding(session, object(), SafetyContext(), 15.5, "state.json")
        return SimpleNamespace(is_active=True, stop=Mock(), _existing_recipe_execution_binding=binding), session

    async def test_limit_requests_only_off_and_preserves_binding(self):
        host, session = self.host()
        with patch("application.recipe_existing_session.advance_in_existing_session", new_callable=AsyncMock,
                   side_effect=RecipeStepStop("LIMIT_STOP")) as advance:
            result = await run_charge_session_tick(host, 14.7, .1, 25., True, 0.)
            self.assertEqual(result["log_event"], "RECIPE_STOP | LIMIT_STOP")
            self.assertTrue(result["turn_off"])
            self.assertNotIn("turn_on", result)
            self.assertEqual(await run_charge_session_tick(host,14.7,.1,25.,True,0.), {"turn_off": True})
            advance.assert_awaited_once()
            host.stop.assert_not_called()

    async def test_unverified_receipt_immediate_off(self):
        host, session = self.host()
        pending = tick(session.recipe, RunnerState(), now_s=100, measurements={}).state
        updated = RecipeSession(session.recipe, session.identity, pending)
        with patch("application.recipe_existing_session.advance_in_existing_session", new_callable=AsyncMock,
                   return_value=(updated, SimpleNamespace(verified=False))):
            result = await run_charge_session_tick(host, 14.7,.1,25.,True,0.)
        self.assertEqual(result["log_event"], "RECIPE_STOP | SAFETY_STOP")
        self.assertTrue(result["turn_off"])
        self.assertEqual(host._existing_recipe_execution_binding.session, updated)


    async def test_diagnostic_pause_requires_fresh_off_before_next_step(self):
        from dataclasses import replace
        r = parse_recipe({"id":"pause","version":1,"steps":[
            {"action":"off","params":{},"until":{"after_seconds":10}},
            {"action":"wait","params":{},"until":{"after_seconds":10}},
            {"action":"set","params":{"voltage_v":14.5,"current_a":1.},
             "until":{"after_seconds":10}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        for index in (0,1):
            for code, reported, stamp, reason in (
                (1,True,100.,"SAFETY_STOP"), (0,True,100.,"SAFETY_STOP"),
                (0,False,50.,"DATA_INVALID"), (None,False,100.,"DATA_INVALID"),
                (0,False,100.,None)):
                with self.subTest(index=index,code=code,reason=reason):
                    host, session = self.host()
                    session = replace(session, recipe=r,
                                      state=RunnerState(StepState(r.digest,index,80.)))
                    host._existing_recipe_execution_binding.session=session
                    live={"output_state_code_v2":code,"_meta":{"output_state_code_v2":{
                        "source":"esp_native_api","source_key":"output_state_code_v2",
                        "native_type":"SensorState","status":"ok","connection_generation":5,
                        "subscription_timestamp_monotonic":stamp}}}
                    with patch("application.charge_session_tick.time.monotonic",return_value=101.), patch(
                          "application.recipe_existing_session.advance_in_existing_session",
                          new_callable=AsyncMock,return_value=(session,None)) as advance:
                        result=await run_charge_session_tick(host,14.,0.,25.,False,0.,
                                                           reported,native_live=live)
                    if reason is None:
                        advance.assert_awaited_once()
                        self.assertEqual(result,{})
                    else:
                        advance.assert_not_awaited()
                        self.assertEqual(result["log_event"],"RECIPE_STOP | "+reason)
                        self.assertTrue(result["turn_off"])
                        self.assertNotIn("turn_on",result)
