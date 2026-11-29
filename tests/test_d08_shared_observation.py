"""Existing observation owners share the read-only contract, no hardware."""
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from application.analytical_observation import publish_recipe_observation, invalidate_recipe_observation
from application.manual_observer_use_case import observe_manual_session_once
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_engine import StepState
from runtime.charge.programs.recipe_runner import RunnerState
from recovery_shadow import ShadowRecoveryRuntime
from tests.test_d08_main_native_evidence import live
from tests.test_d08_exposure_trace import add_exposure_fields
from tests.test_modularization_manual_observer_contract import FakeSession


def snapshot(t, *, output=1, generation=5, current=.5, limit=1.2):
    report=live(t,current=current,iset=limit,output=output,generation=generation)
    add_exposure_fields(report,14.*current)
    report["switch"]="on" if output else "off"
    return report


class RecipeObservationTests(unittest.TestCase):
    def setUp(self):
        self.runtime=ShadowRecoveryRuntime(battery_id="battery",started_at=1.)
        self.host=SimpleNamespace(_v2_runtime=self.runtime,_v2_battery_id="battery")
        self.recipe=parse_recipe({"id":"test","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.7,"current_a":1.2},"until":{"after_seconds":90}},
            {"action":"set","params":{"voltage_v":14.7,"current_a":1.2},"until":{"after_seconds":90}},
            {"action":"off","params":{},"until":{"after_seconds":1}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        self.binding=SimpleNamespace(session=RecipeSession(self.recipe,RecipeExecutionIdentity("session","trace"),
            RunnerState(step=StepState(self.recipe.digest,0,1.))))
    def observe(self,report,t,interrupted=False):
        publish_recipe_observation(self.host,self.binding,report,now_s=t+1000,
                                   now_monotonic=t+1,interrupted=interrupted)
        return self.host._analytical_conclusion
    def step(self,index):
        self.binding.session=replace(self.binding.session,state=RunnerState(
            step=StepState(self.recipe.digest,index,100.)))
    def test_same_existing_analyzer_and_no_shadow_decision(self):
        with patch.object(self.runtime,"observe",side_effect=AssertionError("policy called")), patch.object(
                self.runtime.tracker._analyzer,"observe",wraps=self.runtime.tracker._analyzer.observe) as call:
            first=self.observe(snapshot(100),100)
            second=self.observe(snapshot(130,current=.4),130)
        self.assertEqual(call.call_count,2)
        self.assertEqual(first.source,"step_recipe")
        self.assertEqual(second.session_id,"session")
        self.assertIs(second.history,self.runtime.tracker.evidence)
        self.assertAlmostEqual(second.signals.metrics.d_current_a_per_min,-.2)
        self.assertIsNone(second.comparable_window)
        self.assertEqual(second.functional.effect.value,"UNKNOWN")
    def test_replay_step_target_gap_off_and_missing_restart_window(self):
        self.observe(snapshot(100),100)
        self.observe(snapshot(130,current=.4),130)
        # Step changes cannot turn old callbacks into fresh physical samples.
        self.step(1)
        invalidate_recipe_observation(self.host)
        self.assertIsNone(self.observe(snapshot(130),130).signals)
        invalidate_recipe_observation(self.host,after_monotonic=155.)
        self.assertIsNone(self.observe(snapshot(150),150).signals)
        self.assertIsNone(self.observe(snapshot(160),160).signals.metrics.d_current_a_per_min)
        self.assertIsNone(self.observe(snapshot(190,limit=1.4),190).signals.metrics.d_current_a_per_min)
        self.assertIsNone(self.observe(snapshot(220,output=0),220).signals)
        self.assertIsNone(self.observe(snapshot(250),250).signals.metrics.d_current_a_per_min)
        self.assertIsNone(self.observe(snapshot(400),400).signals.metrics.d_current_a_per_min)
        self.assertIsNone(self.observe(None,430).signals)
        self.assertIsNone(self.observe(snapshot(460,generation=6),460).signals.metrics.d_current_a_per_min)
        self.assertIsNone(self.observe(snapshot(490,generation=6),490,interrupted=True).signals)
        self.step(2)
        self.assertIsNone(self.observe(snapshot(520,generation=6),520).signals)


class ManualObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_read_is_projected_without_second_analyzer_or_poll(self):
        session=FakeSession(live=snapshot(100))
        session.session_identity=SimpleNamespace(session_id="manual-one")
        with patch("application.analytical_observation.time.monotonic",return_value=101.):
            await observe_manual_session_once(session)
        conclusion=session._analytical_conclusion
        self.assertEqual(session.execution_port.read_calls,1)
        self.assertEqual(conclusion.source,"manual")
        self.assertEqual(conclusion.session_id,"manual-one")
        self.assertTrue(conclusion.native_fresh)
        self.assertTrue(conclusion.sample_valid)
        self.assertIsNone(conclusion.signals)
        self.assertIsNone(conclusion.comparable_window)
        self.assertEqual(conclusion.functional.effect.value,"UNKNOWN")
        session.execution_port.read_live=AsyncMock(side_effect=RuntimeError("test read loss"))
        with self.assertRaises(RuntimeError):
            await observe_manual_session_once(session)
        self.assertIsNone(session._analytical_conclusion)
