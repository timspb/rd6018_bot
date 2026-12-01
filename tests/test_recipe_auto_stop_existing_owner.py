"""Production RECIPE_STOP: existing Output owner, durable STOP and no replay.

No new executor or physical hardware. Uses ephemeral fsynced runner/journal
and real VirtualESP Native post-command R18 proof.
"""
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
from application.controller_action_execution import execute_controller_action_batch
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_session_lifecycle import RecipeSession
from application.execution_intent.models import SafetyContext
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_engine import StepState
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.programs.recipe_runner_store import save_runner
from runtime.charge.programs.recipe_journal import read_events


class RecipeStopExistingOwnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path=Path(self.temp.name)
        self.recipe=parse_recipe({
            "id":"synthetic_stop","version":1,"steps":[
                {"action":"set","params":{"voltage_v":14.1,"current_a":1.0},
                 "until":{"after_seconds":10.0}},
                {"action":"off","params":{},"until":{"after_seconds":1.}},
            ]},max_voltage_v=15.5,max_current_a=7.2)
        self.state_path=path/"runner.json"
        self.journal_path=path/"events.jsonl"
        initial=RunnerState(step=StepState(self.recipe.digest,0,100.))
        save_runner(self.state_path,self.recipe,initial)
        self.esp=VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port=build_port(self.esp,quarantine=False)
        self.binding=ExistingRecipeBinding(
            RecipeSession(self.recipe,RecipeExecutionIdentity("stop-session","trace"),
                          initial),self.port,SafetyContext(),15.5,
            self.state_path,journal_path=self.journal_path)
        self.controller=SimpleNamespace(
            current_stage="Main Charge",
            _existing_recipe_execution_binding=self.binding)
        self.notifications=[]
        self.logs=[]

    async def execute(self,actions=None,callback=True):
        task=None
        if callback:
            async def post_off():
                await asyncio.sleep(.01)
                self.esp.publish()
            task=asyncio.create_task(post_off())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",
                       .1 if callback else .005):
                return await execute_controller_action_batch(
                    actions if actions is not None else {
                        "turn_off":True,"log_event":"RECIPE_STOP | DATA_INVALID"},
                    await self.esp.get_all_live(),
                    execution_port=self.port,controller=self.controller,
                    battery_v=14.,current=.2,temp=25.,ah=1.,
                    max_stage_current_a=5.,recipe_voltage_ceiling_v=15.5,
                    notify=lambda *a,**kw:self.notifications.append((a,kw)),
                    log_event=lambda *a:self.logs.append(a),
                    logger=logging.getLogger("test:recipe-stop"))
        finally:
            if task is not None:
                await task

    def stop_events(self):
        if not self.journal_path.exists():
            return []
        return [event for event in read_events(self.journal_path)
                if event["event"]=="STOP_REQUESTED"]

    async def test_real_charge_tick_bad_native_reaches_same_physical_owner_and_stop(self):
        from dataclasses import replace
        from application.charge_session_tick import run_charge_session_tick
        from unittest.mock import Mock
        from runtime.charge.programs.recipe_runner_store import load_runner
        # Already running a recipe but OFF/REST has no fresh Native R18.
        # The real stage tick must request STOP and the real dispatcher must
        # write the durable STOP fence AFTER physical containment.
        state=RunnerState(step=StepState(self.recipe.digest,1,100.))
        save_runner(self.state_path,self.recipe,state)
        self.binding.session=replace(self.binding.session,state=state)
        self.controller.is_active=True
        self.controller._cap_current=lambda value:value
        self.controller.stop=Mock()
        with patch("application.charge_session_tick.time.time",return_value=102.):
            actions=await run_charge_session_tick(
                self.controller,14.,.2,25.,True,0.1,
                output_is_on=True,native_live={})
        self.assertTrue(actions["turn_off"])
        self.assertIn("RECIPE_STOP | DATA_INVALID",actions["log_event"])
        self.assertIsNone(await self.execute(actions))
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(len(self.stop_events()),1)
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(load_runner(self.state_path,self.recipe),state)
        self.controller.stop.assert_not_called()

    async def test_real_native_off_and_durable_stop_fence(self):
        self.assertIsNone(await self.execute())
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(len(self.stop_events()),1)
        self.assertIn("DATA_INVALID",self.stop_events()[0]["detail"])
        self.assertEqual(len(self.logs),1)
        self.assertIn("DURABLE_OFF_CONFIRMED",self.logs[0][-1])
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertTrue(self.notifications[0][1]["critical"])
        # Exact same STOP never creates another budget/window revision.
        self.assertIsNone(await self.execute())
        self.assertEqual(len(self.stop_events()),1)
        self.assertEqual(self.esp.commands,["OFF","OFF"])

    async def test_missing_native_callback_still_fences_recipe_without_off_claim(self):
        with self.assertRaisesRegex(RuntimeError,"no_new_native_off_proof"):
            await self.execute(callback=False)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(len(self.stop_events()),1)
        self.assertEqual(self.logs,[])

    async def test_preexisting_durable_pending_recovers_stop_without_replay(self):
        from dataclasses import replace
        from runtime.charge.programs.recipe_dispatch import propose_action
        from runtime.charge.programs.recipe_engine import StepDecision
        from runtime.charge.programs.recipe_runner_store import load_runner
        state=load_runner(self.state_path,self.recipe)
        second_step=StepState(self.recipe.digest,1,125.)
        proposal=propose_action(self.recipe,StepDecision(second_step,False,False,
                                                          "off",{}))
        new_state=replace(state,step=second_step,pending=proposal)
        save_runner(self.state_path,self.recipe,new_state)
        self.assertNotEqual(self.binding.session.state,new_state)
        self.assertIsNone(await self.execute())
        self.assertEqual(self.binding.session.state,new_state)
        self.assertEqual(len(self.stop_events()),1)
        self.assertEqual(self.stop_events()[0]["action_id"],proposal.action_id)
        self.assertEqual(self.esp.commands,["OFF"])

    async def test_mixed_stop_cannot_enable_or_mutate_setpoints(self):
        with self.assertRaisesRegex(RuntimeError,"cannot mix"):
            await self.execute({
                "turn_off":True,"turn_on":True,"set_voltage":15.,
                "log_event":"RECIPE_STOP | DATA_INVALID",
            },callback=False)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.logs,[])
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.esp.rd.writes,[(18,0)])


if __name__=="__main__":
    unittest.main()
