"""ONE existing START trace: MAIN endpoint -> Native OFF -> FINISH SET/tail/OFF.

All numeric chemistry, physical edges and batteries are synthetic fixtures.
No node104, firmware, physical battery or service deployed.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,Mock,patch

from pb_domain import ChargeIntent
from application.main_finish_continuation import (
    prepare_main_finish_continuation,prepare_start_main_finish,
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.execution_intent.models import SafetyContext
from tests.test_d08_finish_existing_stage_execution import ActualFinishOwnerTests


class IntegratedMainFinishOwnerTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture=ActualFinishOwnerTests(
            methodName="test_exact_model_endpoint_hold_off_then_terminal_durable_finish")
        await fixture.asyncSetUp()
        self.fixture=fixture
        self.addCleanup(fixture.temp.cleanup)
        self.host=fixture.host
        self.host.STAGE_MAIN="Main Charge"
        self.host.STAGE_DONE="Done"
        self.host.current_stage=self.host.STAGE_MAIN
        self.host._v2_trace_session_id="finish-session"
        self.host._v2_trace_started_at=50.
        self.host._v2_battery_id=fixture.battery.battery_id
        self.host._v2_intent=ChargeIntent.NORMAL
        self.host._step_recipe_session_identity=None
        self.host._native_recipe_session_selection=None
        self.host._model_finish_off_pending=False
        self.host._recipe_tick_fault=None
        self.host._save_session=Mock()
        self.host._existing_recipe_execution_binding=None
        fixture.port.output=True
        fixture.path.unlink()

        self.plan=prepare_main_finish_continuation(
            battery=fixture.battery,review=fixture.review,
            trace_session_id="finish-session",started_at_s=50.,
            safety_context=SafetyContext(),
            voltage_ceiling_v=15.5,current_ceiling_a=7.2,
            physical_off_upper_s=15.,
            physical_containment_reference="physical-edge:virtual-hard-limit",
            state_path=fixture.path,
            journal_path=Path(fixture.temp.name)/"finish_events.jsonl",
        )
        self.host._model_finish_continuation=self.plan
        self.fixture.port.review_model_finish_physical_envelope=AsyncMock(
            return_value={
                "through_off_upper_s":15.,
                "physical_containment_proven":True,
                "evidence_reference":"physical-edge:virtual-hard-limit",
            })

        self.edge_actions=[]
        async def fake_edge_action(*,action,request_id,budget_ms=None):
            self.edge_actions.append((action,request_id,budget_ms))
            return {
                "armed":action=="arm","tripped":False,
                "request_id":request_id,
                "remaining_s":(budget_ms/1000 if action=="arm" else 0.),
            }
        self.fixture.port.execute_model_finish_watchdog_action=fake_edge_action

    async def test_one_trace_main_off_to_native_model_finish_full_execution(self):
        actions={}
        self.assertTrue(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))
        self.assertEqual(self.host.current_stage,self.host.STAGE_MAIN)
        self.assertTrue(self.host.is_active)
        self.assertTrue(actions["model_main_finish_off_proof_required"])
        self.assertNotIn("normal_completion_off_proof_required",actions)
        self.assertNotIn("turn_on",actions)
        self.host._save_session.assert_called_once_with(14.,.2,1.)

        # The real port's separate post-command R18 proof arrives here.
        # This test's witness is explicitly virtual, not a real RD receipt.
        self.fixture.port.output=False
        binding=commit_verified_main_off_to_finish(
            self.host,port=self.fixture.port,
            main_off_witness="execution-port-off:virtual-main-r18",
            observed_at_s=99.5)
        self.assertIs(binding,self.host._existing_recipe_execution_binding)
        self.assertEqual(binding.session.identity.session_id,"finish-session")
        self.assertEqual(binding.manufacturer_finish_owner.session_id,
                         "finish-session")
        self.assertIsNone(self.host._model_finish_continuation)
        self.assertFalse(self.host._model_finish_off_pending)
        self.assertFalse(self.fixture.path.exists())
        self.fixture.binding=binding
        # The synthetic port reports two *distinct* verified Native OFF
        # source IDs. These are fixtures, not a physical hardware claim.
        actual_disable=self.fixture.port.disable
        off_count=[0]
        async def witnessed_disable(*args,**kwargs):
            result=await actual_disable(*args,**kwargs)
            off_count[0]+=1
            return SimpleNamespace(
                accepted=result.accepted,verified=result.verified,
                native_off_witness_reference=(
                    "execution-port-off:virtual-finish-"+str(off_count[0])))
        self.fixture.port.disable=witnessed_disable

        # No second START call: first SET is the existing durable recipe runner.
        self.assertEqual(await self.fixture.tick(
            100.,0.,native=self.fixture.off_native()),{})
        self.assertEqual(self.fixture.port.actions,[("enable",14.)])
        self.assertEqual([x[0] for x in self.edge_actions],["arm"])
        self.assertTrue(self.host._model_finish_watchdog_armed)
        for at in (110.,170.,230.,290.,350.,400.):
            self.assertEqual(await self.fixture.tick(
                at,.2,native=self.fixture.on_native(.2)),{})
        self.assertEqual(await self.fixture.tick(
            412.,.2,native=self.fixture.on_native(.2)),{})
        self.assertEqual(self.fixture.port.actions,
                         [("enable",14.),("off",0)])
        self.assertTrue(binding.manufacturer_finish_owner.endpoint_off_verified)
        with patch(
            "application.main_post_off_rest_receipt."
            "persist_normal_terminal_off_observation",return_value=True
        ) as terminal_cas:
            final=await self.fixture.tick(
                414.,0.,native=self.fixture.off_native())
        self.assertEqual(final["log_event"],
                         "FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(self.host.current_stage,self.host.STAGE_DONE)
        self.assertIsNone(self.host._existing_recipe_execution_binding)
        self.assertEqual(off_count[0],2)
        self.assertEqual([x[0] for x in self.edge_actions],["arm","clear"])
        self.assertEqual(self.edge_actions[0][1],self.edge_actions[1][1])
        self.assertFalse(self.host._model_finish_watchdog_armed)
        self.assertTrue(binding.manufacturer_finish_owner.
                        terminal_off_witness_reference.endswith("-2"))
        self.fixture.stop.assert_not_called()
        terminal_cas.assert_called_once()
        self.assertEqual(terminal_cas.call_args.kwargs["witness"],
                         "execution-port-off:virtual-finish-2")
        self.assertEqual(self.host._save_session.call_count,2)

    async def test_real_virtual_esp_main_off_then_same_port_finish_on_and_two_offs(self):
        import asyncio
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        esp=VirtualESP()
        self.assertTrue(esp.arm_managed())
        self.assertTrue(await esp.turn_on())
        esp.commands.clear()
        esp.rd.writes.clear()
        port=build_port(esp,quarantine=False)
        # VirtualESP's low-level get_all_live intentionally exposes the
        # Modbus register but omits the canonical HA 'switch' string.
        # The real production adapter receives both via canonicalization.
        original_live=esp.get_all_live
        async def canonical_virtual_live():
            live=await original_live()
            from rd6018_telemetry import canonicalize_live
            raw={**live,
                 "battery_voltage":14., "voltage":(
                     14. if live["output_state_code_v2"] else 0.),
                 "temp_ext":25., "temp_int":28.,
                 "ovp_readback_v2":14.5,"ocp_readback_v2":.6}
            for key in ("battery_voltage","voltage","temp_ext",
                        "temp_int","set_voltage_readback_v2",
                        "set_current_readback_v2","ovp_readback_v2",
                        "ocp_readback_v2","protection_code"):
                raw["_meta"][key]={"status":"ok","age_s":0.}
            return canonicalize_live(raw)
        esp.get_all_live=canonical_virtual_live
        port.review_model_finish_physical_envelope=AsyncMock(
            return_value=dict(
                through_off_upper_s=15.,
                physical_containment_proven=True,
                evidence_reference="physical-edge:virtual-hard-limit"))
        async def physical_virtual_edge_action(*,action,request_id,budget_ms=None):
            # Real original ExecutionPort, virtual ESP service response only.
            self.edge_actions.append((action,request_id,budget_ms))
            if action=="arm":
                self.assertEqual(esp.rd.fc03(18)[0],0)  # ARM before first ON
            elif action=="clear":
                self.assertEqual(esp.rd.fc03(18)[0],0)  # verified terminal OFF
            return {"armed":action=="arm","tripped":False,
                    "request_id":request_id,
                    "remaining_s":budget_ms/1000 if action=="arm" else 0.}
        port.execute_model_finish_watchdog_action=physical_virtual_edge_action
        self.fixture.port=port
        self.fixture.esp=esp
        actions={}
        self.assertTrue(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))

        async def physical_callback():
            await asyncio.sleep(.01)
            esp.publish()
        callback=asyncio.create_task(physical_callback())
        try:
            with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
                off=await port.execute_controller_actions(
                    actions,{},max_stage_current_a=7.2,
                    recipe_voltage_ceiling_v=15.5)
        finally:
            await callback
        self.assertTrue(off.normal_completion_off_confirmed)
        self.assertTrue(off.normal_completion_off_evidence_id.startswith(
            "execution-port-off:"))
        self.assertEqual(esp.rd.writes,[(18,0)])
        self.assertEqual(esp.commands,["OFF"])

        binding=commit_verified_main_off_to_finish(
            self.host,port=port,
            main_off_witness=off.normal_completion_off_evidence_id,
            observed_at_s=99.5)
        self.fixture.binding=binding
        first=await self.fixture.tick(
            100.,0.,native=self.fixture.off_native())
        self.assertEqual(first,{})
        self.assertTrue(esp.rd.fc03(18)[0])
        self.assertEqual(esp.rd.writes,[(18,0),(8,1400),(9,50),(18,1)])
        self.assertEqual([x[0] for x in self.edge_actions],["arm"])
        for at in (110.,170.,230.,290.,350.,400.):
            self.assertEqual(await self.fixture.tick(
                at,.2,native=self.fixture.on_native(.2)),{})

        async def protected_finish_tick(t,amps,live):
            callback=asyncio.create_task(physical_callback())
            try:
                with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
                    return await self.fixture.tick(t,amps,native=live)
            finally:
                await callback
        self.assertEqual(await protected_finish_tick(
            412.,.2,self.fixture.on_native(.2)),{})
        self.assertTrue(binding.manufacturer_finish_owner.endpoint_off_verified)
        self.assertTrue(binding.manufacturer_finish_owner.
                        endpoint_off_witness_reference.startswith(
                            "execution-port-off:"))
        self.assertFalse(esp.rd.fc03(18)[0])

        with patch("application.main_post_off_rest_receipt."
                   "persist_normal_terminal_off_observation",
                   return_value=True) as saved:
            final=await protected_finish_tick(
                414.,0.,self.fixture.off_native())
        self.assertEqual(final["log_event"],
                         "FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED")
        self.assertEqual(esp.rd.writes,[(18,0),(8,1400),(9,50),(18,1),(18,0),(18,0)])
        self.assertFalse(esp.rd.fc03(18)[0])
        self.assertEqual(self.host.current_stage,self.host.STAGE_DONE)
        self.assertEqual([x[0] for x in self.edge_actions],["arm","clear"])
        self.assertEqual(self.edge_actions[0][1],self.edge_actions[1][1])
        self.assertTrue(binding.manufacturer_finish_owner.
                        terminal_off_witness_reference.startswith(
                            "execution-port-off:"))
        saved.assert_called_once()
        self.assertEqual(
            saved.call_args.kwargs["witness"],
            binding.manufacturer_finish_owner.terminal_off_witness_reference)

    async def test_unconfirmed_arm_never_enables_output_or_retries(self):
        actions={}
        self.assertTrue(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))
        self.fixture.port.output=False
        binding=commit_verified_main_off_to_finish(
            self.host,port=self.fixture.port,
            main_off_witness="execution-port-off:virtual-main-r18",
            observed_at_s=99.5)
        self.fixture.binding=binding
        attempts=[]
        async def uncertain_arm(*,action,request_id,budget_ms=None):
            attempts.append((action,request_id,budget_ms))
            return None  # Native transport disconnected / no post-command ACK.
        self.fixture.port.execute_model_finish_watchdog_action=uncertain_arm
        rejected=await self.fixture.tick(
            100.,0.,native=self.fixture.off_native())
        self.assertTrue(rejected["turn_off"])
        self.assertIn("SAFETY_STOP",rejected["log_event"])
        self.assertFalse(self.fixture.port.output)
        self.assertEqual(self.fixture.port.actions,[])
        self.assertEqual(len(attempts),1)
        again=await self.fixture.tick(
            102.,0.,native=self.fixture.off_native())
        self.assertTrue(again["turn_off"])
        self.assertEqual(len(attempts),1)
        self.assertFalse(self.fixture.path.exists())

    async def test_first_finish_set_stops_when_physical_bound_disappears(self):
        actions={}
        self.assertTrue(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))
        self.fixture.port.output=False
        binding=commit_verified_main_off_to_finish(
            self.host,port=self.fixture.port,
            main_off_witness="execution-port-off:virtual-main-r18",
            observed_at_s=99.5)
        self.fixture.binding=binding
        self.fixture.port.review_model_finish_physical_envelope=AsyncMock(
            return_value=None)
        attempt=await self.fixture.tick(
            100.,0.,native=self.fixture.off_native())
        self.assertTrue(attempt["turn_off"])
        self.assertIn("DATA_INVALID",attempt["log_event"])
        self.assertEqual(self.fixture.port.actions,[])
        self.assertFalse(self.fixture.path.exists())
        self.assertEqual(binding.session.state.pending,None)

    async def test_no_fake_off_or_wrong_session_can_attach_finish(self):
        actions={}
        self.assertTrue(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))
        for witness in ("rd-ack:off",None):
            with self.subTest(witness=witness):
                with self.assertRaises(ValueError):
                    commit_verified_main_off_to_finish(
                        self.host,port=self.fixture.port,
                        main_off_witness=witness,observed_at_s=100.)
        self.assertIsNone(self.host._existing_recipe_execution_binding)
        self.host._v2_battery_id="other-battery"
        with self.assertRaises(ValueError):
            commit_verified_main_off_to_finish(
                self.host,port=self.fixture.port,
                main_off_witness="execution-port-off:virtual",
                observed_at_s=100.)

    async def test_unqualified_model_cannot_replace_normal_completion(self):
        self.host._model_finish_continuation=None
        actions={}
        self.assertFalse(request_main_finish_off(
            self.host,actions=actions,now=99.,
            voltage=14.,current=.2,ah=1.))
        self.assertEqual(actions,{})
        self.assertFalse(self.host._model_finish_off_pending)
        self.host._save_session.assert_not_called()

    async def test_start_requires_actual_original_port_physical_contract(self):
        pending=SimpleNamespace(
            intent=ChargeIntent.NORMAL,battery_id=self.fixture.battery.battery_id,
            profile="Ca/Ca",capacity_ah=72.)
        app=SimpleNamespace(
            _cap_current=lambda x:x,_user_recipe_catalog=None)
        params=dict(
            port=SimpleNamespace(),app=app,pending=pending,
            started_at_s=50.,trace_session_id="finish-session",
            safety_context=SafetyContext(),voltage_ceiling_v=15.5,
            selected_recipe=None,selected_native=None)
        self.assertIsNone(await prepare_start_main_finish(**params))
        from battery_registry import StoredServiceReview
        from pb_domain import BatteryCondition
        from runtime.charge.evidence.service_assessment import (
            FunctionalAssessment,ServiceReviewEvidence,
        )
        record=StoredServiceReview(
            review_id=7,identity=self.fixture.battery,
            condition=BatteryCondition.UNKNOWN,reviewed_at=40.,
            intent=ChargeIntent.NORMAL,recipe_scope="default",
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None,
                manufacturer_finish_review=self.fixture.review),
            current=True,
        )
        source=SimpleNamespace(
            review_model_finish_physical_envelope=AsyncMock(
                return_value=dict(
                    through_off_upper_s=15.,
                    physical_containment_proven=True,
                    evidence_reference="physical-edge:virtual-hard-limit")))
        with patch("battery_registry.latest_service_review",
                   new=AsyncMock(return_value=record)):
            ready=await prepare_start_main_finish(**(params|{"port":source}))
            self.assertIsNotNone(ready)
            self.assertEqual(ready.trace_session_id,"finish-session")
            self.assertEqual(ready.review,self.fixture.review)
            self.assertTrue(ready.physical_containment_reference.startswith(
                "physical-edge:"))
            source.review_model_finish_physical_envelope.assert_awaited_once()


if __name__=="__main__":
    import unittest
    unittest.main()
