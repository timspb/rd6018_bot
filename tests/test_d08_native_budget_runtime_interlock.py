"""D08 numeric Native recovery cannot actuate through an old/bypassed START.

Uses the real existing application action dispatcher and VirtualESP physical
owner. Hardware, HA, node104, and production DB are never touched.
"""
from dataclasses import replace
from types import SimpleNamespace
import asyncio
import logging
import unittest
from unittest.mock import AsyncMock, patch

from application.controller_action_execution import execute_controller_action_batch
from application.native_budget_runtime_interlock import (
    inspect_native_runtime_disposition,requires_native_runtime_check,
)
from tests.test_d08_p11_review_source import P11ReviewedSourceTests


class NativeBudgetRuntimeInterlockTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
        fixture=P11ReviewedSourceTests(); fixture.setUp()
        self.record=fixture.record
        self.binding=fixture.binding
        self.selected=fixture.selection
        self.esp=VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port=build_port(self.esp,quarantine=False)
        self.controller=SimpleNamespace(
            _service_review_binding=self.binding,
            _native_recipe_session_selection=self.selected,
            _v2_trace_session_id="session-a",_v2_battery_id="battery",
            current_stage="Main",
        )
        self.logs=[]

    async def dispatch(self,actions,*,record=None):
        from application import execution_port as port_module
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        task=asyncio.create_task(late_callback())
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record if record is None else record)),patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
            with self.assertRaises(RuntimeError) as raised:
                await execute_controller_action_batch(
                    actions,await self.esp.get_all_live(),
                    execution_port=self.port,controller=self.controller,
                    battery_v=14.1,current=.8,temp=25.,ah=3.,
                    max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                    notify=lambda *a,**kw: None,
                    log_event=lambda *a: self.logs.append(a),
                    logger=logging.getLogger("synthetic-native-budget"))
        await task
        return str(raised.exception)

    async def test_direct_first_start_enable_never_bypasses_numeric_budget(self):
        from application.execution_intent.models import ExecutionIntent,SafetyContext
        intent=ExecutionIntent(14.8,1.0,"AUTO_START","synthetic:native",
                               SafetyContext(limits_reference="research"))
        self.port.app.charge_controller=self.controller
        identity=SimpleNamespace(session_id="session-a",trace_id="trace-a")
        from application import execution_port as port_module
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        tick=asyncio.create_task(late_callback())
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record)),patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
            result=await self.port.enable(intent,identity=identity,
                                          recipe_voltage_ceiling_v=17.)
        await tick
        self.assertFalse(result.accepted)
        self.assertFalse(result.verified)
        self.assertIn("native_budget_owner_hold:",result.reason)
        self.assertIn(":off_verified",result.reason)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_direct_reenable_and_programming_never_bypass_numeric_budget(self):
        self.port.app.charge_controller=self.controller
        from application import execution_port as port_module
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record)),patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
            self.assertFalse(await self.port.request_verified_on())
            self.assertFalse(await self.port.program_voltage(16.0))
            self.assertFalse(await self.port.program_current(2.0))
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_unavailable_registry_denies_direct_output_enable(self):
        from application.execution_intent.models import ExecutionIntent,SafetyContext
        self.port.app.charge_controller=self.controller
        intent=ExecutionIntent(14.8,1.,"AUTO_START","synthetic:native",
                               SafetyContext())
        from application import execution_port as port_module
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                side_effect=OSError("synthetic SQLite outage"))),patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
            result=await self.port.enable(intent,
                identity=SimpleNamespace(session_id="session-a",trace_id="t"),
                recipe_voltage_ceiling_v=17.)
        self.assertFalse(result.verified)
        self.assertIn("native_runtime_review_unavailable",result.reason)
        self.assertIn(":off_unconfirmed",result.reason)
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_protective_off_never_waits_for_review_or_is_replaced(self):
        from application import execution_port as port_module
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        tick=asyncio.create_task(late_callback())
        # The existing protective OFF path is allowed even if the registry is
        # unavailable and R18 is currently ON. No redundant OFF/no quarantine.
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                side_effect=OSError("registry down"))) as review, patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.12):
            result=await execute_controller_action_batch(
                {"turn_off":True},await self.esp.get_all_live(),
                execution_port=self.port,controller=self.controller,
                battery_v=14.1,current=.8,temp=25.,ah=3.,
                max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                notify=lambda *a,**kw: None,log_event=lambda *a: self.logs.append(a),
                logger=logging.getLogger("synthetic-native-budget"))
        await tick
        review.assert_not_awaited()
        self.assertIsNone(result)
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])

    async def test_protective_off_does_not_hide_unreviewed_setpoint(self):
        reason=await self.dispatch({"turn_off":True,"set_voltage":16.})
        self.assertIn("physical OFF verified",reason)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])

    async def test_p11_off_marker_cannot_hide_energizing_action_in_same_batch(self):
        p11={"action":"TERMINAL_OFF_REVIEW",
             "reason":"desulfation_p11_diagnostic_off_review",
             "automatic_resume":False,"physical_off_proven":False}
        for extra in ({"set_voltage":16.}, {"set_current":2.},
                      {"turn_on":True},
                      {"desulf_verified_current_reduction":{"x":1}},
                      {"verified_enable_transition":{"kind":"recovery_safe_wait_to_main"}}):
            with self.subTest(extra=extra):
                # Reinitialize only the virtual actuator and the current
                # quarantine fence between independent batches.
                from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
                self.esp=VirtualESP()
                self.assertTrue(self.esp.arm_managed())
                self.assertTrue(await self.esp.turn_on())
                self.esp.commands.clear()
                self.esp.rd.writes.clear()
                self.port=build_port(self.esp,quarantine=False)
                reason=await self.dispatch({
                    "p11_diagnostic_pause":p11,"turn_off":True,**extra})
                self.assertIn("Native reviewed recovery blocked",reason)
                self.assertTrue(self.port.session_recovery_guard.quarantined)
                self.assertEqual(self.esp.commands,["OFF"])
                self.assertEqual(self.esp.rd.writes,[(18,0)])

    async def test_valid_p11_off_only_may_reach_existing_terminal_off_path(self):
        from application.native_budget_runtime_interlock import enforce_native_runtime_interlock
        from application import execution_port as port_module
        p11={"action":"TERMINAL_OFF_REVIEW",
             "reason":"desulfation_p11_diagnostic_off_review",
             "automatic_resume":False,"physical_off_proven":False}
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                side_effect=OSError("registry unavailable"))) as review:
            await enforce_native_runtime_interlock(
                controller=self.controller,
                actions={"p11_diagnostic_pause":p11,"turn_off":True},
                live=await self.esp.get_all_live(),execution_port=self.port)
        review.assert_not_awaited()
        self.assertEqual(self.esp.commands,[])
        self.assertFalse(self.port.session_recovery_guard.quarantined)

    async def test_unadmitted_numeric_setpoint_contained_no_v_i_or_on(self):
        reason=await self.dispatch({"set_voltage":16.,"set_current":2.,"turn_on":True})
        self.assertIn("physical OFF verified",reason)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertEqual(self.logs,[])

    async def test_active_numeric_no_action_is_still_contained(self):
        reason=await self.dispatch({})
        self.assertIn("physical OFF verified",reason)
        self.assertEqual(self.esp.rd.writes,[(18,0)])

    async def test_stale_review_and_native_identity_refuse_next_enable(self):
        stale=SimpleNamespace(**{**vars(self.record),"current":False})
        reason=await self.dispatch({"turn_on":True},record=stale)
        self.assertIn("physical OFF verified",reason)
        self.assertIn("native_runtime_review_stale",
                      self.port.session_recovery_guard.state.reason)
        self.assertEqual(self.esp.rd.writes,[(18,0)])

    async def test_output_ack_without_post_native_callback_is_not_off_proof(self):
        from application import execution_port as port_module
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record)),patch.object(
                port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
            with self.assertRaises(RuntimeError):
                await execute_controller_action_batch(
                    {"turn_on":True},await self.esp.get_all_live(),
                    execution_port=self.port,controller=self.controller,
                    battery_v=14.1,current=.8,temp=25.,ah=3.,
                    max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                    notify=lambda *a,**kw: None,log_event=lambda *a: self.logs.append(a),
                    logger=logging.getLogger("synthetic-native-budget"))
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.logs,[])

    async def test_ordinary_native_unreviewed_numeric_domain_not_modified(self):
        normal=replace(self.record.evidence,desulfation_domain=None,
                       reviewed_budget=None,p11_diagnostic_off_reference="")
        record=SimpleNamespace(**{**vars(self.record),"evidence":normal})
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=record)):
            decision=await inspect_native_runtime_disposition(self.controller)
        self.assertFalse(decision.block)
        self.assertEqual(decision.reason,"ordinary_native_recovery")
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[])

    async def test_missing_native_selection_is_not_unreviewed_bypass(self):
        self.controller._native_recipe_session_selection=None
        decision=await inspect_native_runtime_disposition(self.controller)
        self.assertTrue(decision.block)
        self.assertEqual(decision.reason,"native_runtime_selection_invalid")
        self.controller._native_recipe_session_selection=self.selected
        self.controller._v2_intent="normal"
        decision=await inspect_native_runtime_disposition(self.controller)
        self.assertTrue(decision.block)
        self.assertEqual(decision.reason,"native_runtime_intent_mismatch")

    async def test_corrupted_native_review_scope_cannot_become_unbound_ordinary(self):
        # Prior code used the possibly corrupted scope to decide if any
        # runtime review was needed. Physical owner must reject that bypass.
        from application.execution_intent.models import ExecutionIntent,SafetyContext
        from application import execution_port as port_module
        self.controller._service_review_binding=replace(self.binding,
            scope="step:synthetic:1")
        decision=await inspect_native_runtime_disposition(self.controller)
        self.assertTrue(decision.block)
        self.assertEqual(decision.reason,"native_runtime_binding_mismatch")
        self.port.app.charge_controller=self.controller
        with patch.object(port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
            result=await self.port.enable(
                ExecutionIntent(14.5,1.0,"AUTO_START","synthetic:native",
                                SafetyContext()),
                identity=SimpleNamespace(session_id="session-a",trace_id="trace-a"),
                recipe_voltage_ceiling_v=17.)
        self.assertFalse(result.accepted)
        self.assertIn("native_runtime_binding_mismatch",result.reason)
        self.assertEqual(self.esp.rd.writes,[(18,0)])
        self.assertEqual(self.esp.commands,["OFF"])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_native_binding_with_invalid_intent_cannot_bypass(self):
        self.controller._service_review_binding=replace(self.binding,intent="normal")
        decision=await inspect_native_runtime_disposition(self.controller)
        self.assertTrue(decision.block)
        self.assertEqual(decision.reason,"native_runtime_intent_invalid")

    async def test_missing_db_blocks_bound_next_command(self):
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                side_effect=OSError("synthetic registry down"))):
            decision=await inspect_native_runtime_disposition(self.controller)
        self.assertTrue(decision.block)
        self.assertEqual(decision.reason,"native_runtime_review_unavailable")

    async def test_real_sqlite_review_cannot_admit_restored_numeric_session(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import (
            init_battery_registry, upsert_battery, record_service_review,
        )
        from pb_domain import ChargeIntent
        await database.close_db()
        original=database.DB_PATH
        root=tempfile.TemporaryDirectory()
        try:
            database.DB_PATH=str(Path(root.name)/"battery.db")
            await init_battery_registry()
            await upsert_battery(self.record.identity,updated_at=100.)
            revision=await record_service_review(
                "battery",intent=ChargeIntent.RECOVERY,
                recipe_scope="native:reviewed:1",
                evidence=self.record.evidence,reviewed_at=101.)
            self.controller._service_review_binding=replace(
                self.binding,review_id=revision)
            result=await inspect_native_runtime_disposition(self.controller)
            self.assertTrue(result.block)
            self.assertTrue(result.numeric_domain)
            self.assertEqual(result.reason,
                             "native_numeric_domain_budget_not_executable")
        finally:
            await database.close_db()
            database.DB_PATH=original
            root.cleanup()

    async def test_real_sqlite_direct_physical_enable_denied_after_review(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import (
            init_battery_registry,upsert_battery,record_service_review,
        )
        from pb_domain import ChargeIntent
        from application.execution_intent.models import ExecutionIntent,SafetyContext
        await database.close_db()
        original=database.DB_PATH
        root=tempfile.TemporaryDirectory()
        try:
            database.DB_PATH=str(Path(root.name)/"battery.db")
            await init_battery_registry()
            await upsert_battery(self.record.identity,updated_at=100.)
            revision=await record_service_review(
                "battery",intent=ChargeIntent.RECOVERY,
                recipe_scope="native:reviewed:1",
                evidence=self.record.evidence,reviewed_at=101.)
            self.controller._service_review_binding=replace(self.binding,
                review_id=revision)
            self.port.app.charge_controller=self.controller
            from application import execution_port as port_module
            with patch.object(port_module,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.005):
                result=await self.port.enable(
                    ExecutionIntent(14.8,1.0,"AUTO_START","numeric:reviewed",
                                    SafetyContext()),
                    identity=SimpleNamespace(session_id="session-a",trace_id="trace-a"),
                    recipe_voltage_ceiling_v=17.)
            self.assertFalse(result.verified)
            self.assertIn("native_numeric_domain_budget_not_executable",result.reason)
            self.assertEqual(self.esp.rd.writes,[(18,0)])
            self.assertEqual(self.esp.commands,["OFF"])
            self.assertTrue(self.port.session_recovery_guard.quarantined)
        finally:
            await database.close_db()
            database.DB_PATH=original
            root.cleanup()

    async def test_ordinary_native_action_routes_through_single_existing_port(self):
        normal=replace(self.record.evidence,desulfation_domain=None,
                       reviewed_budget=None,p11_diagnostic_off_reference="")
        record=SimpleNamespace(**{**vars(self.record),"evidence":normal})
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=record)):
            await execute_controller_action_batch(
                {},await self.esp.get_all_live(),
                execution_port=self.port,controller=self.controller,
                battery_v=14.1,current=.8,temp=25.,ah=3.,
                max_stage_current_a=5.,recipe_voltage_ceiling_v=17.,
                notify=lambda *a,**kw: None,log_event=lambda *a: self.logs.append(a),
                logger=logging.getLogger("synthetic-native-budget"))
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes,[])
        self.assertEqual(self.esp.commands,[])

    def test_check_both_numeric_and_string_output_on(self):
        self.assertTrue(requires_native_runtime_check({},
                        {"output_state_code_v2":1}))
        self.assertTrue(requires_native_runtime_check({},
                        {"output_state_code_v2":"1"}))
        self.assertFalse(requires_native_runtime_check({},
                         {"output_state_code_v2":0}))
        self.assertTrue(requires_native_runtime_check({"set_current":1.},{}))
        self.assertTrue(requires_native_runtime_check({},{}))
        self.assertTrue(requires_native_runtime_check({},
                        {"output_state_code_v2":"unknown"}))


if __name__=="__main__":
    unittest.main()
