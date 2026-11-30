"""P11 actual append-only review + existing budget journal source contract.

All provenance and clocks below are synthetic. No live hardware, START or ON.
"""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import unittest

from application.p11_review_source import bind_p11_current_review, P11ReviewPermit
from pb_domain import BatteryIdentity, BatteryChemistry, BatteryCondition, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence, FunctionalAssessment, SessionServiceReview,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection, _digest
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity, BudgetPlan, ScopeLimits, PhaseLimits, BudgetLedger,
    ElapsedBounds, ExposureReservation, ReservationEntry,
)
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from tests.test_d08_p11_diagnostic_pause import P11DiagnosticPauseTests
from tests.test_d08_desulf_p09_workpoint import PIN


class P11ReviewedSourceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture = P11DiagnosticPauseTests()
        fixture.setUp()
        self.reason = "independent:matched-diagnostic-question"
        self.request = replace(fixture.request, context=replace(
            fixture.request.context,
            alternatives=(ReviewedAlternative("diagnostic-off", None, self.reason),)))
        payload = {"name":"reviewed", "version":1,
                   "base_recipe_id":"native_efb_recovery", "overrides":PIN}
        self.selection = NativeRecipeSessionSelection(
            "reviewed", 1, "native_efb_recovery", "EFB", "recovery",
            tuple(sorted(PIN.items())), _digest(payload))
        self.binding = SessionServiceReview(
            7, "session-a", "battery", "recovery", "native:reviewed:1")
        idn = BudgetIdentity("session-a", "battery", 7,
                             "native:reviewed:1", self.selection.content_sha256)
        pair = self.request.context.budgets
        phase = PhaseLimits("desulf", ScopeLimits(
            pair.phase.domain, pair.phase.max_wall_s, pair.phase.max_attempts))
        program = ScopeLimits(pair.program.domain, pair.program.max_wall_s,
                              pair.program.max_attempts)
        self.reviewed = ReviewedBudgetPlan(
            self.selection.content_sha256, program, (phase,), ("desulf",),
            "independent:review:budget")
        self.ledger = BudgetLedger(
            BudgetPlan(idn, program, (phase,)),
            ElapsedBounds("epoch",0.,0.,"initial-clock"),
            "verified-initial-off",
            entries=(ReservationEntry(ExposureReservation(
                "synthetic-one", "desulf",
                ElapsedBounds("epoch",10.,10.,"clock-owner"), 10., 15., 2.,
                "enforced-bounds")),), reviewed=True)
        evidence = ServiceReviewEvidence(
            FunctionalAssessment.INSUFFICIENT, "confirmed_loss", False,
            function_reference="independent:load",
            history_reference="independent:history",
            method_reference="independent:method",
            domain_reference=self.request.domain.evidence_reference,
            defect_reference="independent:inspection",
            desulfation_domain=self.request.domain,
            reviewed_budget=self.reviewed,
            p11_diagnostic_off_reference=self.reason)
        self.record = SimpleNamespace(
            current=True, review_id=7, recipe_scope="native:reviewed:1",
            intent=ChargeIntent.RECOVERY, condition=BatteryCondition.UNKNOWN,
            identity=BatteryIdentity("battery",BatteryChemistry.EFB,72.,"test","model"),
            evidence=evidence)

    async def evaluate(self, *, request=None, record=None, ledger=None,
                       binding=None, selected=None):
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record if record is None else record)), patch(
                "application.recovery_budget_store.read_budget",new=AsyncMock(
                return_value=(1, self.ledger if ledger is None else ledger))):
            return await bind_p11_current_review(
                self.request if request is None else request,
                binding=self.binding if binding is None else binding,
                selected_native=self.selection if selected is None else selected)

    async def test_exact_persisted_review_and_pending_reservation_produce_permit(self):
        accepted = await self.evaluate()
        self.assertIsInstance(accepted, P11ReviewPermit)
        self.assertEqual(accepted.request, self.request)
        self.assertEqual((accepted.review_id,accepted.budget_revision),(7,1))
        self.assertIsNone(await self.evaluate(record=SimpleNamespace(
            **{**vars(self.record), "current": False})))
        self.assertIsNone(await self.evaluate(binding=replace(self.binding,review_id=8)))
        self.assertIsNone(await self.evaluate(ledger=replace(self.ledger,reviewed=False)))
        self.assertIsNone(await self.evaluate(ledger=replace(self.ledger,entries=())))
        self.assertIsNone(await self.evaluate(ledger=replace(self.ledger,
                                                               invalid_reason="bad-clock")))
        self.assertIsNone(await self.evaluate(request=replace(self.request,
                          context=replace(self.request.context,
                              independent_reason="unreviewed"))))
        self.assertIsNone(await self.evaluate(request=replace(self.request,
                          context=replace(self.request.context,
                              budgets=replace(self.request.context.budgets,
                                  program=replace(self.request.context.budgets.program,
                                      exposure=replace(self.request.context.budgets.program.exposure,
                                          potential_on_upper_s=1.)))))))

    async def test_p11_reason_roundtrips_existing_append_only_sqlite_review(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import (
            init_battery_registry, upsert_battery, record_service_review,
            latest_service_review,
        )
        await database.close_db()
        original = database.DB_PATH
        root = tempfile.TemporaryDirectory()
        try:
            database.DB_PATH = str(Path(root.name) / "reviews.db")
            await init_battery_registry()
            battery = self.record.identity
            await upsert_battery(battery, updated_at=100.)
            review_id = await record_service_review(
                battery.battery_id, intent=ChargeIntent.RECOVERY,
                recipe_scope="native:reviewed:1",
                evidence=self.record.evidence, reviewed_at=101.)
            restored = await latest_service_review(battery.battery_id)
            self.assertEqual(restored.review_id, review_id)
            self.assertTrue(restored.current)
            self.assertEqual(restored.evidence.p11_diagnostic_off_reference,
                             self.reason)
            self.assertEqual(restored.evidence.reviewed_budget,
                             self.reviewed)
        finally:
            await database.close_db()
            database.DB_PATH = original
            root.cleanup()

    async def test_real_desulf_owner_consumes_only_registry_bound_permit(self):
        from runtime.charge.runtime.recovery_scaffold import apply_desulfation_authority_tick
        from runtime.charge.decisions import AuthorityAction
        from tests.test_d123_p3_desulfation_completion_effect import DesulfationCompletionEffectTests
        from tests.test_d08_p11_diagnostic_pause import P11DiagnosticPauseTests
        permit = await self.evaluate()
        self.assertIsInstance(permit, P11ReviewPermit)
        host = DesulfationCompletionEffectTests()._host("EFB")
        host._v2_battery_id = "battery"
        host._native_recipe_session_selection = self.selection
        host._service_review_binding = self.binding
        host._p11_diagnostic_pause_request = self.request
        host._p11_reviewed_source_permit = permit
        specimen = P11DiagnosticPauseTests()
        specimen.setUp()
        with patch.object(host, "_save_session"), patch(
            "runtime.charge.programs.native_recipe_session.native_target_parameters",
            return_value={"duration_hours":2.}):
            actions = {}
            decision = apply_desulfation_authority_tick(
                host, timestamp_s=2000., voltage=14.1, current=.8,
                temp=25., ah=3., actions=actions,
                exposure=specimen.native)
        self.assertIs(decision.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertTrue(actions["turn_off"])
        self.assertEqual(actions["p11_diagnostic_pause"]["automatic_resume"], False)
        self.assertNotIn("set_voltage", actions)
        self.assertNotIn("set_current", actions)

    def test_explicit_p11_review_field_requires_method_domain_and_budget(self):
        with self.assertRaises(ValueError):
            replace(self.record.evidence, reviewed_budget=None)
        with self.assertRaises(ValueError):
            replace(self.record.evidence, method_reference="")
        with self.assertRaises(ValueError):
            replace(self.record.evidence, p11_diagnostic_off_reference=123)


if __name__ == "__main__":
    unittest.main()
