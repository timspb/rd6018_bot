"""D12.10/P11 existing DESULF stage -> reviewed terminal OFF, no auto resume.

Synthetic research budgets and Native callbacks; not a physical OFF proof.
"""
import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from runtime.charge.strategy.p11_diagnostic_pause import (
    P11DiagnosticPauseRequest, evaluate_p11_diagnostic_pause,
)
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.evidence.service_assessment import SessionServiceReview
from runtime.charge.runtime.recovery_scaffold import apply_desulfation_authority_tick
from runtime.charge.decisions import AuthorityAction
from tests.test_d08_desulfation_research import ResearchDesulfationTests
from tests.test_d08_desulf_p09_workpoint import native_exposure
from tests.test_d123_p3_desulfation_completion_effect import DesulfationCompletionEffectTests


class P11DiagnosticPauseTests(unittest.TestCase):
    def setUp(self):
        fixture = ResearchDesulfationTests()
        fixture.setUp()
        self.native = native_exposure(
            voltage=14.1, upper=14.5, current_i=1., actual_i=.8,
            mode=1, output=1)
        context = replace(
            fixture.context,
            alternatives=(ReviewedAlternative("diagnostic-off", None,
                                             "study:reviewed:rest"),),
            selected_alternative_id="diagnostic-off",
            independent_reason="independent:matched-diagnostic-question",
        )
        self.request = P11DiagnosticPauseRequest(
            session_id="session-a", battery_id="battery", review_id=7,
            recipe_scope="native:reviewed:1", timestamp_s=2000.,
            domain=fixture.domain, exposure=fixture.exposure,
            context=context)

    def evaluate(self, request=None, native=None, **changes):
        args = dict(
            request=self.request if request is None else request,
            session_id="session-a", battery_id="battery", review_id=7,
            recipe_scope="native:reviewed:1", timestamp_s=2000.,
            native_exposure=self.native if native is None else native)
        args.update(changes)
        return evaluate_p11_diagnostic_pause(**args)

    def test_exact_review_and_bounded_native_match_admits_off_only(self):
        self.assertEqual(self.evaluate(), "desulfation_p11_diagnostic_off_review")
        for bad in (
            replace(self.request, timestamp_s=1999.),
            replace(self.request, review_id=8),
            replace(self.request, battery_id="other"),
            replace(self.request, recipe_scope="default"),
            replace(self.request, context=replace(self.request.context,
                                                 independent_reason="")),
            replace(self.request, context=replace(self.request.context,
                                                 selected_alternative_id="missing")),
            replace(self.request, context=replace(self.request.context,
                                                 comparable_window=False)),
            replace(self.request, context=replace(self.request.context,
                                                 transition_active=True)),
            replace(self.request, context=replace(self.request.context,
                                                 budgets=replace(
                                                     self.request.context.budgets,
                                                     program=replace(
                                                         self.request.context.budgets.program,
                                                         max_wall_s=60.)))),
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(self.evaluate(request=bad))
        for bad in (
            native_exposure(voltage=14.2, upper=14.5,
                            current_i=1., actual_i=.8),
            native_exposure(voltage=14.1, upper=14.5,
                            current_i=1., actual_i=.8, interrupted=True),
            native_exposure(voltage=14.1, upper=14.5,
                            current_i=1., actual_i=.8, valid=False),
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(self.evaluate(native=bad))

    def test_real_desulf_owner_routes_qualified_p11_to_existing_off_stop(self):
        host = DesulfationCompletionEffectTests()._host("EFB")
        host._v2_battery_id = "battery"
        host._native_recipe_session_selection = SimpleNamespace(
            name="reviewed", version=1)
        host._service_review_binding = SessionServiceReview(
            7, "session-a", "battery", "recovery", "native:reviewed:1")
        host._p11_diagnostic_pause_request = self.request
        from application.p11_review_source import P11ReviewPermit
        host._p11_reviewed_source_permit = P11ReviewPermit(self.request, 7, 1)
        with patch.object(host, "_save_session"), patch(
            "runtime.charge.programs.native_recipe_session.native_target_parameters",
            return_value={"duration_hours":2.}):
            actions = {}
            decision = apply_desulfation_authority_tick(
                host, timestamp_s=2000., voltage=14.1,
                current=.8, temp=25., ah=3., actions=actions,
                exposure=self.native)
        self.assertIs(decision.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(host.current_stage, host.STAGE_DONE)
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on", actions)
        self.assertNotIn("set_voltage", actions)
        self.assertNotIn("set_current", actions)
        self.assertEqual(actions["p11_diagnostic_pause"]["automatic_resume"], False)
        self.assertEqual(actions["p11_diagnostic_pause"]["physical_off_proven"], False)
        self.assertIn("TARGET_UNESTABLISHED", actions["log_event_sub"])
        self.assertIsNone(host._recovery_safe_wait)

    def test_raw_unreviewed_host_request_does_not_trigger_terminal_off(self):
        host = DesulfationCompletionEffectTests()._host("EFB")
        host._v2_battery_id = "battery"
        host._native_recipe_session_selection = SimpleNamespace(
            name="reviewed", version=1)
        host._service_review_binding = SessionServiceReview(
            7, "session-a", "battery", "recovery", "native:reviewed:1")
        host._p11_diagnostic_pause_request = self.request
        with patch.object(host, "_save_session"), patch(
            "runtime.charge.programs.native_recipe_session.native_target_parameters",
            return_value={"duration_hours":2.}):
            actions = {}
            decision = apply_desulfation_authority_tick(
                host, timestamp_s=2000., voltage=14.1,
                current=.8, temp=25., ah=3., actions=actions,
                exposure=self.native)
        self.assertIs(decision.action, AuthorityAction.CONTINUE)
        self.assertEqual(host.current_stage, host.STAGE_DESULFATION)
        self.assertNotIn("p11_diagnostic_pause", actions)
        self.assertNotIn("turn_off", actions)
        self.assertNotIn("set_voltage", actions)
        self.assertNotIn("set_current", actions)


class P11ExistingPhysicalPortTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from tools.rd6018_full_stack_dryrun import VirtualESP, build_port
        self.esp = VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.commands.clear()
        self.esp.rd.writes.clear()
        self.port = build_port(self.esp, quarantine=False)
        self.actions = {
            "p11_diagnostic_pause": {
                "action": "TERMINAL_OFF_REVIEW",
                "reason": "desulfation_p11_diagnostic_off_review",
                "automatic_resume": False,
                "physical_off_proven": False,
            },
            "turn_off": True,
        }

    async def execute(self, actions=None):
        return await self.port.execute_controller_actions(
            self.actions if actions is None else actions,
            await self.esp.get_all_live(),
            max_stage_current_a=5., recipe_voltage_ceiling_v=17.,
        )

    async def test_native_r18_off_proof_after_real_port_output_command(self):
        from application import execution_port as boundary
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        task = asyncio.create_task(late_callback())
        with patch.object(boundary, "NATIVE_OFF_EVIDENCE_TIMEOUT_S", .2):
            result = await self.execute()
        await task
        self.assertTrue(result.p11_off_confirmed)
        self.assertTrue(result.p11_off_evidence_id.startswith("execution-port-off:"))
        self.assertFalse(result.final_verification_failed)
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.fc03(18), (0,))
        self.assertEqual(self.esp.commands, ["OFF"])
        self.assertEqual(self.esp.rd.writes, [(18, 0)])

    async def test_native_r18_off_receipt_exposes_measured_latency_only(self):
        from application import execution_port as boundary
        from application.operator_recovery_clearance import VerifiedOffEvidence
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        tick=asyncio.create_task(late_callback())
        with patch.object(boundary,"NATIVE_OFF_EVIDENCE_TIMEOUT_S",.2):
            evidence=await self.port.request_verified_off_evidence()
        await tick
        self.assertIsInstance(evidence,VerifiedOffEvidence)
        self.assertTrue(evidence.transaction_id.startswith("execution-port-off:"))
        self.assertIsNotNone(evidence.off_requested_monotonic)
        self.assertIsNotNone(evidence.native_r18_observed_monotonic)
        self.assertIsNotNone(evidence.off_observed_upper_s)
        self.assertGreaterEqual(evidence.off_observed_upper_s,0.)
        self.assertLessEqual(evidence.off_requested_monotonic,
                             evidence.native_r18_observed_monotonic)
        self.assertLessEqual(evidence.native_r18_observed_monotonic,
                             evidence.issued_monotonic)
        self.assertAlmostEqual(evidence.off_observed_upper_s,
                               evidence.issued_monotonic-evidence.off_requested_monotonic)
        # Legacy independently sourced receipts still have the original API.
        previous=VerifiedOffEvidence("old-synthetic",1.)
        self.assertIsNone(previous.off_observed_upper_s)

    async def test_unconfirmed_off_ack_quarantines_even_if_r18_zero(self):
        from application import execution_port as boundary
        # No Native callback newer than physical OFF completion.
        with patch.object(boundary, "NATIVE_OFF_EVIDENCE_TIMEOUT_S", .005):
            result = await self.execute()
        self.assertFalse(result.p11_off_confirmed)
        self.assertTrue(result.final_verification_failed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.fc03(18), (0,))
        self.assertEqual(self.esp.rd.writes, [(18, 0)])

    async def test_application_records_verified_off_only_after_native_witness(self):
        import logging
        from application.controller_action_execution import execute_controller_action_batch
        from application import execution_port as boundary
        events = []
        async def late_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        tick = asyncio.create_task(late_callback())
        with patch.object(boundary, "NATIVE_OFF_EVIDENCE_TIMEOUT_S", .2):
            result = await execute_controller_action_batch(
                self.actions, await self.esp.get_all_live(),
                execution_port=self.port,
                controller=SimpleNamespace(current_stage="Done"),
                battery_v=14.1, current=.8, temp=25., ah=3.,
                max_stage_current_a=5., recipe_voltage_ceiling_v=17.,
                notify=lambda *a, **k: None,
                log_event=lambda *a: events.append(a),
                logger=logging.getLogger("synthetic:p11"))
        await tick
        self.assertIsNone(result)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "Done")
        self.assertIn("P11_DIAGNOSTIC_OFF_CONFIRMED", events[0][-1])
        self.assertIn("execution-port-off:", events[0][-1])
        self.assertIn("measured_off_response_upper_s=", events[0][-1])
        self.assertEqual(self.esp.rd.writes, [(18, 0)])

    async def test_application_does_not_log_unverified_off(self):
        import logging
        from application.controller_action_execution import execute_controller_action_batch
        from application import execution_port as boundary
        events = []
        with patch.object(boundary, "NATIVE_OFF_EVIDENCE_TIMEOUT_S", .005):
            with self.assertRaises(RuntimeError):
                await execute_controller_action_batch(
                    self.actions, await self.esp.get_all_live(),
                    execution_port=self.port,
                    controller=SimpleNamespace(current_stage="Done"),
                    battery_v=14.1, current=.8, temp=25., ah=3.,
                    max_stage_current_a=5., recipe_voltage_ceiling_v=17.,
                    notify=lambda *a, **k: None,
                    log_event=lambda *a: events.append(a),
                    logger=logging.getLogger("synthetic:p11"))
        self.assertEqual(events, [])
        self.assertTrue(self.port.session_recovery_guard.quarantined)

    async def test_p11_metadata_cannot_smuggle_on_or_setpoints(self):
        malicious = dict(self.actions, turn_on=True, set_voltage=17.5)
        with patch.object(self.port, "request_emergency_off", wraps=self.port.request_emergency_off):
            result = await self.execute(malicious)
        self.assertFalse(result.p11_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.esp.rd.writes, [(18, 0)])
        self.assertNotIn("ON", self.esp.commands)
        self.assertNotIn("V", self.esp.commands)


if __name__ == "__main__":
    unittest.main()
