"""D08 reviewed FINISH: real production recipe tick, durable runner and owner OFF.

All manufacturer numbers and physical evidence are synthetic. NO firmware,
node104, or real battery. No secondary stage owner, START or output writer.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import tempfile
import time
import unittest

from application.charge_session_tick import run_charge_session_tick
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import (
    RecipeSession, restore_durable_recipe_session,
)
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.execution_intent.models import SafetyContext
from application.manufacturer_finish_existing_owner import (
    FinishExistingOwner, make_reviewed_finish_recipe,
)
from runtime.charge.programs.recipe_engine import StepState
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.programs.recipe_runner_store import save_runner, load_runner
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from tests.test_d08_manufacturer_finish_review import review
from tests.test_d08_manufacturer_finish_program import program, observation
from tests.test_user_recipe_full_cycle import FakePort
from pb_domain import BatteryIdentity, BatteryChemistry


def evidence(physical=True, **changes):
    defaults = dict(
        native_fresh=physical, physical_upper_bounds_qualified=physical,
        physical_containment_qualified=physical,
        current_setpoint_readback_qualified=physical,
    )
    defaults.update(changes)
    return observation(**defaults)


class ActualFinishOwnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.battery=BatteryIdentity("synthetic:finish",BatteryChemistry.CA_CA,
                                     72.,"Synthetic Maker","Model-77")
        self.review=replace(review(FinishRequirement.SEPARATE_FINISH_REQUIRED),
                            program=program())
        self.recipe=make_reviewed_finish_recipe(
            self.review,battery=self.battery,recipe_id="reviewed_finish",
            version=1,max_voltage_v=15.5,max_current_a=7.2)
        self.port=FakePort()
        self.stop=Mock()
        self.now=100.
        self.current=.3
        self.finish_observation=evidence(
            wall_upper_s=100.,possible_on_upper_s=100.,
            reviewed_endpoint_hold_s=0.,current_a=.3)
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"finish_runner.json"
        initial=RunnerState(step=StepState(self.recipe.digest,0,self.now))
        save_runner(self.path,self.recipe,initial)
        identity=RecipeExecutionIdentity("finish-session","finish-trace")
        self.owner=FinishExistingOwner(
            self.review,"finish-session",self.battery.battery_id,
            self.recipe.digest, observation_from_owner=lambda:self.finish_observation)
        self.binding=ExistingRecipeBinding(
            RecipeSession(self.recipe,identity,initial),self.port,
            SafetyContext(),15.5,self.path,
            manufacturer_finish_owner=self.owner)
        self.host=SimpleNamespace(
            is_active=True,_existing_recipe_execution_binding=self.binding,
            _cap_current=lambda x:x,stop=self.stop)

    def off_native(self):
        return {
            "switch":False,"output_state_code_v2":0,
            "_meta":{"output_state_code_v2":{
                "source":"esp_native_api","source_key":"output_state_code_v2",
                "native_type":"SensorState","status":"ok",
                "connection_generation":1,
                "subscription_timestamp_monotonic":time.monotonic(),
            }}
        }

    @staticmethod
    def on_native(current, *, generation=1, stamp=None, mode=0, iset=.5):
        stamp=time.monotonic() if stamp is None else stamp
        fields={
            "battery_voltage":14.,"current":current,"temp_ext":25.,
            "regulation_code":mode,"output_state_code_v2":1,
            "set_voltage_readback_v2":14.,"set_current_readback_v2":iset,
            "ovp":14.5,"ocp":.6,"protection_code":0,
        }
        alias={"set_voltage_readback_v2":"configured_voltage",
               "set_current_readback_v2":"configured_current",
               "ovp":"ovp_readback_v2","ocp":"ocp_readback_v2"}
        return {**fields,"switch":True,
            "_meta":{key:{
                "source":"esp_native_api", "source_key":alias.get(key,key),
                "native_type":"SensorState", "status":"ok",
                "connection_generation":generation,
                "subscription_timestamp_monotonic":stamp,
                "device_id":0,"key":index,
            } for index,key in enumerate(fields,1)}}

    async def tick(self,now,current,*,obs=None,native=None):
        self.current=current
        if obs is not None:
            self.finish_observation=obs
        output_is_on=(self.port.output if hasattr(self.port,"output")
                      else self.esp.rd.fc03(18)[0] == 1)
        if native is None and output_is_on:
            native=self.on_native(current)
        with patch("application.charge_session_tick.time.time",return_value=now):
            return await run_charge_session_tick(
                self.host,14.,current,25.,True,0.1,
                output_is_on=output_is_on,native_live=native)

    async def test_in_session_finish_first_set_after_verified_main_off(self):
        # Original managed output starts OFF at the post-MAIN handoff.
        # The existing recipe runner and port execute the FIRST SET, then
        # successive Native samples drive FINISH without another START owner.
        self.port.output=False
        self.owner.observation_from_owner=None
        self.owner.physical_guard_proven=True
        self.owner.physical_off_upper_s=15.
        self.owner.energization_lower_bound_s=95.
        from dataclasses import replace
        self.binding.session=replace(self.binding.session,state=RunnerState())
        self.path.unlink()
        self.assertEqual(await self.tick(100.,0.,native=self.off_native()),{})
        self.assertEqual(self.port.actions,[("enable",14.)])
        self.assertTrue(self.port.output)
        self.assertEqual(load_runner(self.path,self.recipe).step.step_index,0)
        self.assertFalse(self.owner.endpoint_off_requested)
        for at in (110.,170.,230.,290.,350.,400.):
            self.assertEqual(await self.tick(at,.2,native=self.on_native(.2)),{})
        self.assertEqual(await self.tick(412.,.2,native=self.on_native(.2)),{})
        self.assertEqual(self.port.actions,[("enable",14.),("off",0)])
        self.assertTrue(self.owner.endpoint_off_verified)
        final=await self.tick(414.,0.,native=self.off_native())
        self.assertEqual(final["log_event"],"FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertTrue(load_runner(self.path,self.recipe).completed)

    async def test_in_session_finish_cannot_energize_without_physical_contract(self):
        from dataclasses import replace
        self.port.output=False
        self.owner.observation_from_owner=None
        self.binding.session=replace(self.binding.session,state=RunnerState())
        self.path.unlink()
        blocked=await self.tick(100.,0.,native=self.off_native())
        self.assertTrue(blocked["turn_off"])
        self.assertIn("DATA_INVALID",blocked["log_event"])
        self.assertEqual(self.port.actions,[])
        self.assertFalse(self.path.exists())

    async def test_exact_model_endpoint_hold_off_then_terminal_durable_finish(self):
        for now,current,obs in (
            (110.,.3,evidence(wall_upper_s=110.,
                possible_on_upper_s=110.,reviewed_endpoint_hold_s=0.,current_a=.3)),
            (200.,.2,evidence(wall_upper_s=200.,
                possible_on_upper_s=200.,reviewed_endpoint_hold_s=50.,current_a=.2)),
        ):
            self.assertEqual(await self.tick(now,current,obs=obs),{})
            self.assertEqual(self.port.actions,[])
            self.assertEqual(load_runner(self.path,self.recipe).step.step_index,0)
        final_obs=evidence(wall_upper_s=500.,possible_on_upper_s=500.,
                           reviewed_endpoint_hold_s=320.,current_a=.2)
        self.assertEqual(await self.tick(500.,.2,obs=final_obs),{})
        self.assertTrue(self.owner.endpoint_off_verified)
        self.assertEqual(self.port.actions,[("off",0)])
        self.assertEqual(load_runner(self.path,self.recipe).step.step_index,1)
        result=await self.tick(502.,0.,native=self.off_native())
        self.assertEqual(result["log_event"],"FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(self.port.actions,[("off",0),("off",0)])
        self.assertTrue(load_runner(self.path,self.recipe).completed)
        self.assertFalse(self.port.output)
        self.stop.assert_called_once_with(clear_session=True)
        self.assertIsNone(self.host._existing_recipe_execution_binding)
        self.assertNotIn("manufacturer_finish_complete",result)

    async def test_actual_native_cv_tail_with_original_runner_clock_reaches_verified_off(self):
        # No synthetic FinishObservation callback: the existing physical
        # recipe owner derives every tail sample from successive Native data.
        self.owner.observation_from_owner=None
        self.owner.physical_guard_proven=True
        self.owner.physical_off_upper_s=15.
        self.owner.energization_lower_bound_s=95.
        for at in (110.,170.,230.,290.,350.,400.):
            self.assertEqual(await self.tick(
                at,.2,native=self.on_native(.2)),{})
            self.assertEqual(self.port.actions,[])
        # At 410s the actual, contiguous held tail has reached 300 seconds.
        result=await self.tick(412.,.2,native=self.on_native(.2))
        self.assertEqual(result,{})
        self.assertTrue(self.owner.endpoint_off_verified)
        self.assertEqual(self.port.actions,[("off",0)])
        self.assertTrue(load_runner(self.path,self.recipe).step.step_index==1)
        result=await self.tick(414.,0.,native=self.off_native())
        self.assertEqual(result["log_event"],"FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(self.port.actions,[("off",0),("off",0)])
        self.assertTrue(load_runner(self.path,self.recipe).completed)

    async def test_native_derived_finish_uses_actual_virtual_esp_off_receipt(self):
        import asyncio
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        esp.commands.clear()
        esp.rd.writes.clear()
        self.esp=esp
        self.port=build_port(esp,quarantine=False)
        self.binding.port=self.port
        self.owner.observation_from_owner=None
        # The independent lease/through-OFF envelope is separately provided
        # for this virtual physical fixture, NOT guessed from current taper.
        self.owner.physical_guard_proven=True
        self.owner.physical_off_upper_s=15.
        self.owner.energization_lower_bound_s=95.
        for at in (110.,170.,230.,290.,350.,400.):
            self.assertEqual(await self.tick(
                at,.2,native=self.on_native(.2)),{})
            self.assertEqual(esp.commands,[])
        async def physical_callback_after_off():
            await asyncio.sleep(.01)
            esp.publish()
        callback=asyncio.create_task(physical_callback_after_off())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
                self.assertEqual(await self.tick(
                    412.,.2,native=self.on_native(.2)),{})
        finally:
            await callback
        self.assertEqual(esp.commands,["OFF"])
        self.assertEqual(esp.rd.writes,[(18,0)])
        self.assertTrue(self.owner.endpoint_off_verified)
        self.assertTrue(
            isinstance(self.owner.endpoint_off_witness_reference,str)
            and self.owner.endpoint_off_witness_reference.startswith(
                "execution-port-off:"))
        self.assertFalse(esp.rd.fc03(18)[0])
        callback=asyncio.create_task(physical_callback_after_off())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
                final=await self.tick(414.,0.,native=self.off_native())
        finally:
            await callback
        self.assertEqual(final["log_event"],"FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(esp.commands,["OFF","OFF"])
        self.assertTrue(load_runner(self.path,self.recipe).completed)

    async def test_native_finish_never_invents_through_off_bound(self):
        self.owner.observation_from_owner=None
        self.owner.physical_guard_proven=False
        self.owner.physical_off_upper_s=None
        rejected=await self.tick(110.,.2,native=self.on_native(.2))
        self.assertTrue(rejected["turn_off"])
        self.assertIn("DATA_INVALID",rejected["log_event"])
        self.assertEqual(self.port.actions,[])
        self.assertFalse(self.owner.endpoint_off_requested)

    async def test_native_finish_requires_actual_hazardous_R16_protection_readbacks(self):
        # OVP/OCP register thresholds are telemetry, not a software trip
        # (current owner canon). R16=3 (OPP) and unknown nonzero remain STOP.
        for changed in (
            {"protection_code":3}, {"protection_code":99},
        ):
            with self.subTest(changed=changed):
                self.owner.native_window=type(self.owner.native_window)()
                self.owner.consumed_native=None
                self.owner.endpoint_off_requested=False
                self.host._recipe_tick_fault=None
                self.owner.observation_from_owner=None
                self.owner.physical_guard_proven=True
                self.owner.physical_off_upper_s=15.
                self.owner.energization_lower_bound_s=95.
                live=self.on_native(.2)
                live.update(changed)
                outcome=await self.tick(110.,.2,native=live)
                self.assertTrue(outcome["turn_off"])
                self.assertIn("DATA_INVALID",outcome["log_event"])
                self.assertEqual(self.port.actions,[])
                self.assertFalse(self.owner.endpoint_off_requested)

    async def test_no_physical_evidence_during_finish_stops_with_off_request(self):
        rejected=await self.tick(125.,.2,obs=evidence(physical=False,
            wall_upper_s=125.,possible_on_upper_s=125.,
            reviewed_endpoint_hold_s=320.,current_a=.2))
        self.assertIn("DATA_INVALID",rejected["log_event"])
        self.assertTrue(rejected["turn_off"])
        self.assertFalse(self.owner.endpoint_off_requested)
        self.assertEqual(self.port.actions,[])
        repeated=await self.tick(200.,.2,obs=evidence(current_a=.2))
        self.assertEqual(repeated,{"turn_off":True})

    async def test_budget_limit_before_tail_never_claims_finish(self):
        rejected=await self.tick(3010.,.2,obs=evidence(
            wall_upper_s=3000.,possible_on_upper_s=3000.,
            reviewed_endpoint_hold_s=320.,current_a=.2))
        self.assertTrue(rejected["turn_off"])
        self.assertIn("LIMIT_STOP",rejected["log_event"])
        self.assertEqual(load_runner(self.path,self.recipe).step.step_index,0)

    async def test_native_current_disagreement_protectively_stops(self):
        rejected=await self.tick(500.,.2,obs=evidence(
            wall_upper_s=500.,possible_on_upper_s=500.,
            reviewed_endpoint_hold_s=320.,current_a=.15))
        self.assertTrue(rejected["turn_off"])
        self.assertIn("DATA_INVALID",rejected["log_event"])
        self.assertEqual(self.port.actions,[])

    async def test_restored_finish_runner_is_inactive_not_auto_resumed(self):
        recovered=restore_durable_recipe_session(
            recipe=self.recipe,identity=self.binding.session.identity,
            state_path=self.path)
        self.assertTrue(recovered.restored_inactive)
        self.binding.session=recovered
        rejected=await self.tick(500.,.2,obs=evidence(current_a=.2))
        self.assertTrue(rejected["turn_off"])
        self.assertIn("SAFETY_STOP",rejected["log_event"])
        self.assertEqual(self.port.actions,[])

    async def test_existing_execution_port_virtual_esp_physically_models_two_off_receipts(self):
        import asyncio
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        esp.commands.clear()
        esp.rd.writes.clear()
        port=build_port(esp,quarantine=False)
        self.port=port
        self.esp=esp
        self.binding.port=port
        original=self.owner.observation_from_owner
        self.owner.observation_from_owner=lambda:evidence(
            wall_upper_s=500.,possible_on_upper_s=500.,
            reviewed_endpoint_hold_s=320.,current_a=.2)
        async def physical_finish_tick(at,current,live):
            async def native_callback_after_actual_off():
                await asyncio.sleep(.01)
                esp.publish()
            callback=asyncio.create_task(native_callback_after_actual_off())
            try:
                with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
                    return await self.tick(at,current,native=live)
            finally:
                await callback
        result=await physical_finish_tick(500.,.2,self.on_native(.2))
        self.assertEqual(result,{})
        self.assertEqual(esp.commands,["OFF"])
        self.assertEqual(esp.rd.writes,[(18,0)])
        self.assertTrue(self.owner.endpoint_off_verified)
        self.assertEqual(esp.rd.fc03(18),(0,))
        result=await physical_finish_tick(502.,0.,self.off_native())
        self.assertEqual(result["log_event"],
                         "FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(esp.commands,["OFF","OFF"])
        self.assertEqual(esp.rd.writes,[(18,0),(18,0)])
        self.assertFalse(port.session_recovery_guard.quarantined)
        self.assertFalse(self.port.guarded_restore_activated_off)
        self.assertTrue(load_runner(self.path,self.recipe).completed)
        self.stop.assert_called_once_with(clear_session=True)
        self.owner.observation_from_owner=original

    async def test_virtual_native_off_callback_loss_does_not_finish_or_retry_on(self):
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        esp.commands.clear()
        esp.rd.writes.clear()
        self.esp=esp
        self.port=build_port(esp,quarantine=False)
        self.binding.port=self.port
        with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
            denied=await self.tick(500.,.2,obs=evidence(
                wall_upper_s=500.,possible_on_upper_s=500.,
                reviewed_endpoint_hold_s=320.,current_a=.2),
                native=self.on_native(.2))
        self.assertTrue(denied["turn_off"])
        self.assertIn("SAFETY_STOP",denied["log_event"])
        self.assertFalse(self.owner.endpoint_off_verified)
        self.assertTrue(self.owner.endpoint_off_requested)
        self.assertNotEqual(load_runner(self.path,self.recipe).pending,None)
        self.assertFalse(load_runner(self.path,self.recipe).completed)
        self.assertEqual(esp.commands,["OFF"])
        self.assertEqual(esp.rd.writes,[(18,0)])
        self.assertTrue((await self.tick(600.,.2,native=self.on_native(.2)))["turn_off"])
        self.assertEqual(esp.commands,["OFF"])
        self.stop.assert_not_called()

    async def test_unreached_finish_tail_stops_at_original_durable_recipe_deadline(self):
        # The reviewed upper-wall observation may still read optimistically
        # OBSERVE. The *original step runner* deadline must independently win;
        # withholding the generic current_lte transition cannot evade timeout.
        original=self.owner.observation_from_owner
        self.owner.observation_from_owner=lambda:evidence(
            wall_upper_s=100.,possible_on_upper_s=100.,
            reviewed_endpoint_hold_s=0.,current_a=.3)
        deadline=self.recipe.steps[0]["timeout_seconds"]+100.
        rejection=await self.tick(deadline,.3)
        self.assertTrue(rejection["turn_off"])
        self.assertIn("LIMIT_STOP",rejection["log_event"])
        self.assertEqual(self.port.actions,[])
        self.assertFalse(self.owner.endpoint_off_requested)
        self.assertFalse(self.owner.endpoint_off_verified)
        self.assertEqual(load_runner(self.path,self.recipe).step.step_index,0)
        self.owner.observation_from_owner=original

    async def test_finish_unqualified_earlier_clock_is_not_continuation(self):
        rejected=await self.tick(99.,.3)
        self.assertTrue(rejected["turn_off"])
        self.assertIn("DATA_INVALID",rejected["log_event"])
        self.assertEqual(self.port.actions,[])

    async def test_native_frozen_replay_or_reconnection_cannot_advance_tail(self):
        for reconnect in (False,True):
            with self.subTest(reconnect=reconnect):
                self.owner.consumed_native=None
                self.host._recipe_tick_fault=None
                first=self.on_native(.3)
                self.assertEqual(await self.tick(110.,.3,obs=evidence(
                    wall_upper_s=110.,possible_on_upper_s=110.,
                    reviewed_endpoint_hold_s=0.,current_a=.3),
                    native=first),{})
                second=first if not reconnect else self.on_native(
                    .3,generation=2)
                rejected=await self.tick(111.,.3,obs=evidence(
                    wall_upper_s=111.,possible_on_upper_s=111.,
                    reviewed_endpoint_hold_s=0.,current_a=.3),native=second)
                self.assertTrue(rejected["turn_off"])
                self.assertIn("DATA_INVALID",rejected["log_event"])
                self.assertEqual(self.port.actions,[])

    def test_reported_cv_at_current_ceiling_is_not_free_native_cv(self):
        # The ESP may report CV while the actual current is indistinguishable
        # from programmed Iset. Such a flag is not an acceptance-current tail.
        reported=self.on_native(.5,mode=0,iset=.5)
        self.assertFalse(self.owner._prove_native_cohort(
            reported,now_monotonic=time.monotonic(),
            voltage_v=14.,current_a=.5))
        self.owner.consumed_native=None
        actual=self.on_native(.2,mode=0,iset=.5)
        self.assertTrue(self.owner._prove_native_cohort(
            actual,now_monotonic=time.monotonic(),
            voltage_v=14.,current_a=.2))

    async def test_native_cc_or_wrong_iset_readback_never_ends_cv_finish(self):
        final=evidence(wall_upper_s=500.,possible_on_upper_s=500.,
                       reviewed_endpoint_hold_s=320.,current_a=.2)
        for live in (self.on_native(.2,mode=1),
                     self.on_native(.2,iset=.3)):
            with self.subTest(live=live):
                self.owner.consumed_native=None
                self.host._recipe_tick_fault=None
                rejected=await self.tick(500.,.2,obs=final,native=live)
                self.assertTrue(rejected["turn_off"])
                self.assertIn("DATA_INVALID",rejected["log_event"])
                self.assertEqual(self.port.actions,[])

    def test_exact_model_and_envelope_are_required_for_finish_recipe(self):
        from dataclasses import replace
        for review_candidate,battery,voltage_limit,current_limit in (
            (self.review,replace(self.battery,model="Different"),15.5,7.2),
            (review(),self.battery,15.5,7.2),
            (self.review,self.battery,13.8,7.2),
            (self.review,self.battery,15.5,.4),
        ):
            with self.subTest(review=review_candidate,
                              battery=battery,limit=voltage_limit):
                with self.assertRaises(ValueError):
                    make_reviewed_finish_recipe(
                        review_candidate,battery=battery,recipe_id="denied",
                        version=1,max_voltage_v=voltage_limit,
                        max_current_a=current_limit)


if __name__=="__main__":
    unittest.main()
