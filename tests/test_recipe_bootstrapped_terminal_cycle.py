"""Integrated recipe tick after START has already verified and persisted first SET.

No physical RD6018 access: port records intended operations in memory.
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from application.charge_session_tick import run_charge_session_tick
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.execution_intent.models import SafetyContext
from runtime.charge.programs.recipe_engine import StepState
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.programs.recipe_runner_store import save_runner, load_runner
from runtime.charge.programs.recipe_schema import parse_recipe
from test_user_recipe_full_cycle import FakePort


class VerifiedStartToTerminalTickTests(unittest.IsolatedAsyncioTestCase):
    async def test_bootstrapped_set_not_replayed_then_terminal_off_verified(self):
        recipe = parse_recipe({
            "id": "cycle", "version": 1, "steps": [
                {"action": "set", "params": {"voltage_v": 13.8, "current_a": 1.2},
                 "until": {"after_seconds": 2}},
                {"action": "off", "params": {}, "until": {"after_seconds": 2}},
            ],
        }, max_voltage_v=15.5, max_current_a=7.2)
        port = FakePort()
        session_id = RecipeExecutionIdentity("already-started", "trace")
        initial = RunnerState(step=StepState(recipe.digest, 0, 100.0))
        session = RecipeSession(recipe, session_id, initial)
        stop = Mock()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "runner.json"
            save_runner(path, recipe, initial)
            binding = ExistingRecipeBinding(session, port, SafetyContext(), 15.5, path)
            host = SimpleNamespace(
                is_active=True, _existing_recipe_execution_binding=binding,
                OVP_OFFSET=0.1, OCP_OFFSET=0.1, _cap_current=lambda x: x,
                stop=stop,
            )
            import time
            for at in (101.0, 102.0, 104.0):
                # After the first verified OFF, the next owner tick must
                # independently observe a fresh Native SensorState=OFF.
                native = None
                if at == 104.0:
                    native = {"switch": False, "output_state_code_v2": 0,
                              "_meta": {"output_state_code_v2": {
                                  "source": "esp_native_api",
                                  "source_key": "output_state_code_v2",
                                  "native_type": "SensorState", "status": "ok",
                                  "connection_generation": 1,
                                  "subscription_timestamp_monotonic": time.monotonic(),
                              }}}
                with patch("application.charge_session_tick.time.time", return_value=at):
                    out = await run_charge_session_tick(
                        host, 13.8, 0.1, 25.0, True, 0.0,
                        output_is_on=port.output, native_live=native,
                    )
                self.assertEqual(out, {})
            self.assertEqual([action[0] for action in port.actions], ["off", "off"])
            self.assertFalse(port.output)
            stop.assert_called_once_with(clear_session=True)
            self.assertIsNone(host._existing_recipe_execution_binding)
            self.assertTrue(load_runner(path, recipe).completed)

    async def test_cyclic_charge_rest_reenters_through_same_production_stage_owner(self):
        import time
        recipe=parse_recipe({"id":"two_rest_cycles","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.2,"current_a":1.1},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":2}},
            {"action":"wait","params":{},"until":{"after_seconds":2}},
            {"action":"set","params":{"voltage_v":14.2,"current_a":1.1},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":2}},
            {"action":"wait","params":{},"until":{"after_seconds":2}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        port=FakePort()
        stop=Mock()
        initial=RunnerState(step=StepState(recipe.digest,0,100.))
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"runner.json"
            save_runner(path,recipe,initial)
            binding=ExistingRecipeBinding(
                RecipeSession(recipe,RecipeExecutionIdentity("s2","t2"),initial),
                port,SafetyContext(),15.5,path)
            host=SimpleNamespace(is_active=True,
                _existing_recipe_execution_binding=binding,
                _cap_current=lambda value:value,stop=stop)
            for at in (102.,104.,106.,108.,110.,112.):
                live=None
                if not port.output:
                    live={"switch":False,"output_state_code_v2":0,
                          "_meta":{"output_state_code_v2":{
                              "source":"esp_native_api",
                              "source_key":"output_state_code_v2",
                              "native_type":"SensorState","status":"ok",
                              "connection_generation":1,
                              "subscription_timestamp_monotonic":time.monotonic(),
                          }}}
                with patch("application.charge_session_tick.time.time",return_value=at):
                    result=await run_charge_session_tick(
                        host,14.2,.1,25.,True,0.,output_is_on=port.output,
                        native_live=live)
                self.assertEqual(result,{},(at,result))
            self.assertEqual([x[0] for x in port.actions],
                             ["off","enable","off","off"])
            self.assertTrue(load_runner(path,recipe).completed)
            self.assertFalse(port.output)
            stop.assert_called_once_with(clear_session=True)
            self.assertIsNone(host._existing_recipe_execution_binding)

    async def test_frozen_native_off_callback_latches_stop_before_next_enable(self):
        import time
        recipe=parse_recipe({"id":"frozen_pause","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.2,"current_a":1.1},
             "until":{"after_seconds":2}},
            {"action":"off","params":{},"until":{"after_seconds":2}},
            {"action":"wait","params":{},"until":{"after_seconds":2}},
            {"action":"set","params":{"voltage_v":14.2,"current_a":1.1},
             "until":{"after_seconds":2}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        port=FakePort()
        stop=Mock()
        initial=RunnerState(step=StepState(recipe.digest,0,100.))
        with tempfile.TemporaryDirectory() as root:
            state=Path(root)/"runner.json"
            save_runner(state,recipe,initial)
            binding=ExistingRecipeBinding(
                RecipeSession(recipe,RecipeExecutionIdentity("freeze","trace"),initial),
                port,SafetyContext(),15.5,state)
            host=SimpleNamespace(is_active=True,
                _existing_recipe_execution_binding=binding,
                _cap_current=lambda value:value,stop=stop)
            async def cycle(at,live=None):
                with patch("application.charge_session_tick.time.time",return_value=at):
                    return await run_charge_session_tick(
                        host,14.2,.1,25.,True,0.,output_is_on=port.output,
                        native_live=live)
            self.assertEqual(await cycle(102.),{})
            self.assertEqual([x[0] for x in port.actions],["off"])
            native={"switch":False,"output_state_code_v2":0,
                    "_meta":{"output_state_code_v2":{
                        "source":"esp_native_api",
                        "source_key":"output_state_code_v2",
                        "native_type":"SensorState", "status":"ok",
                        "connection_generation":1,
                        "subscription_timestamp_monotonic":time.monotonic(),
                    }}}
            self.assertEqual(await cycle(104.,native),{})
            # Same SensorState is still under a 20s freshness threshold,
            # but absolutely cannot justify transitioning WAIT -> SET.
            rejected=await cycle(106.,native)
            self.assertTrue(rejected["turn_off"])
            self.assertIn("DATA_INVALID",rejected["log_event"])
            self.assertEqual([x[0] for x in port.actions],["off"])
            self.assertEqual(load_runner(state,recipe).step.step_index,2)
            self.assertFalse(load_runner(state,recipe).completed)
            repeated=await cycle(108.,native)
            self.assertTrue(repeated["turn_off"])
            self.assertEqual([x[0] for x in port.actions],["off"])
            stop.assert_not_called()

    async def test_real_recipe_stage_owner_refuses_wait_without_fresh_native_r18(self):
        import time
        recipe = parse_recipe({
            "id": "rest_then_charge", "version": 1,
            "steps": [
                {"action": "set", "params": {"voltage_v": 14.2, "current_a": 1.1},
                 "until": {"after_seconds": 2}},
                {"action": "off", "params": {}, "until": {"after_seconds": 2}},
                {"action": "wait", "params": {}, "until": {"after_seconds": 2}},
                {"action": "set", "params": {"voltage_v": 14.2, "current_a": 1.1},
                 "until": {"after_seconds": 2}},
            ],
        }, max_voltage_v=15.5, max_current_a=7.2)
        port = FakePort()
        stop = Mock()
        initial = RunnerState(step=StepState(recipe.digest, 0, 100.0))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "runner.json"
            save_runner(path, recipe, initial)
            binding = ExistingRecipeBinding(
                RecipeSession(recipe, RecipeExecutionIdentity("s", "t"), initial),
                port, SafetyContext(), 15.5, path,
            )
            host = SimpleNamespace(is_active=True,
                _existing_recipe_execution_binding=binding,
                _cap_current=lambda x:x,stop=stop)
            async def tick(now, native=None):
                with patch("application.charge_session_tick.time.time", return_value=now):
                    return await run_charge_session_tick(
                        host,14.2,.1,25.,True,0.,output_is_on=port.output,
                        native_live=native)
            self.assertEqual(await tick(102.),{})
            self.assertEqual([x[0] for x in port.actions],["off"])
            fresh = {"switch":False,"output_state_code_v2":0,
                     "_meta":{"output_state_code_v2":{
                         "source":"esp_native_api",
                         "source_key":"output_state_code_v2",
                         "native_type":"SensorState", "status":"ok",
                         "connection_generation":1,
                         "subscription_timestamp_monotonic":time.monotonic(),
                     }}}
            self.assertEqual(await tick(104.,fresh),{})
            # This tick is WAIT; a missing Native report MUST NOT authorize
            # the next SET/ON even if the last OFF command had succeeded.
            denied = await tick(106.,None)
            self.assertTrue(denied["turn_off"])
            self.assertIn("DATA_INVALID",denied["log_event"])
            self.assertEqual([x[0] for x in port.actions],["off"])
            saved = load_runner(path,recipe)
            self.assertEqual(saved.step.step_index,2)
            self.assertIsNone(saved.pending)
            self.assertTrue((await tick(108.,fresh))["turn_off"])
            self.assertEqual([x[0] for x in port.actions],["off"])
            self.assertFalse(port.output)
            stop.assert_not_called()
