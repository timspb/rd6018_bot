"""D12.10/P11 existing DESULF stage -> reviewed terminal OFF, no auto resume.

Synthetic research budgets and Native callbacks; not a physical OFF proof.
"""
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


if __name__ == "__main__":
    unittest.main()
