"""D08: pre-START registry facts are used without granting an actuator action."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pb_domain import BatteryChemistry, BatteryCondition, BatteryIdentity, BatteryLifecycle, ChargeIntent
from battery_registry import BatteryRecord, StoredServiceReview, RecoveryCycleEvidence
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceObservation, ServiceReviewEvidence, ServiceStrategy,
)
from application.prestart_service_read_model import load_initial_service_assessment
from application.start_preflight import StartPreflightService
from tests.test_start_preflight import _App, request


class RegistryAssessmentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.battery = BatteryIdentity("b1", BatteryChemistry.AGM, 70, "M", "A")
        self.observation = ServiceObservation(12.7, 0., 24., "esp_native_api", "sample-1", True)
        self.cycle = RecoveryCycleEvidence(
            "b1", 101., ChargeIntent.NORMAL, completed_at=130., outcome="completed")
        self.record = BatteryRecord(self.battery, BatteryLifecycle(
            measured_capacity_ah=45., internal_resistance_mohm=5.))
        self.review = StoredServiceReview(
            review_id=9, identity=self.battery, condition=BatteryCondition.UNKNOWN,
            reviewed_at=150., intent=ChargeIntent.RECOVERY, recipe_scope="default",
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss", dangerous_defect=None,
                function_reference="external_load_test:9", history_reference="history:9"),
            current=True)

    def registry(self, *, review=None, record=None, cycles=None):
        return SimpleNamespace(
            get_battery=AsyncMock(return_value=self.record if record is None else record),
            latest_service_review=AsyncMock(return_value=self.review if review is None else review),
            list_recovery_cycles=AsyncMock(return_value=[self.cycle] if cycles is None else cycles),
        )

    async def test_current_review_and_completed_history_are_used_without_inventing_charge_need(self):
        registry = self.registry()
        result = await load_initial_service_assessment(
            battery=self.battery, observation=self.observation, registry=registry)
        self.assertEqual(result.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("function_assessed", result.facts)
        self.assertIn("history_available", result.facts)
        self.assertIn("capacity_estimate_recorded_method_unverified", result.facts)
        self.assertIn("resistance_estimate_recorded_method_unverified", result.facts)
        registry.get_battery.assert_awaited_once_with("b1")

    async def test_reviewed_recovery_method_becomes_visible_without_hv_permission(self):
        from dataclasses import replace
        from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
        from runtime.charge.evidence.service_assessment import RecoveryReview
        from tests.test_d08_recovery_budget_ledger import fixture
        base=fixture().plan
        domain=base.phases[0].limits.domain
        budget=ReviewedBudgetPlan(
            "a"*64,base.program,base.phases,
            (base.phases[0].phase_id,),"synthetic:reviewed-budget")
        self.battery=BatteryIdentity(
            "b1", BatteryChemistry.AGM,70,"Synthetic","Reviewed model")
        self.record=replace(self.record,identity=self.battery)
        evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.INSUFFICIENT,
            history_kind="confirmed_loss",dangerous_defect=False,
            function_reference="synthetic:external-load-test",
            history_reference="synthetic:confirmed-functional-loss",
            method_reference="synthetic:reviewed-method",
            domain_reference=domain.evidence_reference,
            defect_reference="synthetic:independent-safety-inspection",
            desulfation_domain=domain,
            reviewed_budget=budget)
        current=replace(self.review,identity=self.battery,evidence=evidence)
        result=await load_initial_service_assessment(
            battery=self.battery,observation=self.observation,
            registry=self.registry(review=current))
        self.assertEqual(result.strategy,ServiceStrategy.RECOVERY_REVIEW)
        self.assertEqual(result.recovery_method_reference,evidence.method_reference)
        self.assertIn("reviewed_recovery_basis_and_existing_admission",result.reasons)
        from application.service_program_preview import preview_service_program
        from runtime.ui.telegram.service_program_route import service_goal_markup
        selected=preview_service_program(self.battery,result,"recovery")
        self.assertEqual(selected.recipe_id,"native_agm_recovery")
        self.assertFalse(selected.physical_start_authorized)
        self.assertEqual(selected.stage_names,(
            "INITIAL_DIAGNOSTICS","TREATMENT_REVIEW","TREATMENT_COMPLETION"))
        actions=[button.callback_data
                 for row in service_goal_markup(
                     chosen_goal="recovery",assessment_strategy=result.strategy.value,
                     preview=selected,
                 ).inline_keyboard for button in row]
        self.assertIn("v2_bat_intent_recovery",actions)
        self.assertNotIn("v2_battery_start",actions)
        self.assertIs(evidence.assess(self.battery,ChargeIntent.RECOVERY),
                      RecoveryReview.CANDIDATE_REVIEWED)
        # Mere existence of a recovery cycle or unbounded method is NOT
        # admission. Neither stale record nor absent budget may show START.
        for invalid in (
            replace(current,current=False),
            replace(current,evidence=replace(evidence,reviewed_budget=None)),
            replace(current,evidence=replace(evidence,dangerous_defect=None,
                       defect_reference="")),
            replace(current,evidence=replace(evidence,
                       ordinary_charge_needed=True,
                       charge_need_reference="synthetic:normal-charge-need")),
        ):
            with self.subTest(invalid=invalid):
                candidate=await load_initial_service_assessment(
                    battery=self.battery,observation=self.observation,
                    registry=self.registry(review=invalid))
                self.assertIsNot(candidate.strategy,ServiceStrategy.RECOVERY_REVIEW)
                self.assertFalse(candidate.recovery_method_reference)
                blocked=preview_service_program(self.battery,candidate,"recovery")
                self.assertIsNone(blocked.recipe_id)
                self.assertEqual(blocked.status,"RECOVERY_METHOD_REVIEW_REQUIRED")
        # D34.36: an independently CURRENT reviewed method remains
        # selectable without an artificial D01 reading ceremony. This
        # assessment is NEVER a physical START/Recovery permission; the
        # original preflight still requires fresh actual Safety telemetry.
        stale=await load_initial_service_assessment(
            battery=self.battery,
            observation=replace(self.observation,fresh=False),
            registry=self.registry(review=current))
        self.assertIs(stale.strategy,ServiceStrategy.RECOVERY_REVIEW)
        self.assertFalse(preview_service_program(
            self.battery,stale,"recovery").physical_start_authorized)

    async def test_reviewed_independent_danger_is_visible_before_start(self):
        from dataclasses import replace
        review = replace(self.review, evidence=replace(
            self.review.evidence, dangerous_defect=True, defect_reference="inspection:1"))
        result = await load_initial_service_assessment(
            battery=self.battery, observation=self.observation,
            registry=self.registry(review=review))
        self.assertEqual(result.strategy, ServiceStrategy.STOP)
        self.assertIn("independently_assessed_dangerous_defect", result.reasons)

    async def test_stale_or_mismatched_review_cannot_suggest_danger(self):
        from dataclasses import replace
        review = replace(self.review, current=False, evidence=replace(
            self.review.evidence, dangerous_defect=True, defect_reference="inspection:1"))
        result = await load_initial_service_assessment(
            battery=self.battery, observation=self.observation,
            registry=self.registry(review=review))
        self.assertEqual(result.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("stale_or_mismatched_review_not_used", result.reasons)

    async def test_registry_failure_is_unknown_and_does_not_reach_port(self):
        registry = self.registry()
        registry.get_battery.side_effect = OSError("synthetic registry unavailable")
        result = await load_initial_service_assessment(
            battery=self.battery, observation=self.observation, registry=registry)
        self.assertEqual(result.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("battery_registry_unavailable", result.reasons)

    async def test_existing_preflight_consumes_independent_registry_evidence(self):
        from dataclasses import replace
        req = request()
        record = BatteryRecord(req.battery_identity, BatteryLifecycle())
        review = replace(self.review, identity=req.battery_identity,
            evidence=replace(self.review.evidence,
                dangerous_defect=True, defect_reference="inspection:1"))
        registry = self.registry(record=record, review=review, cycles=[])
        app = _App()
        result = await StartPreflightService(app, registry=registry).evaluate(req)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.STOP)
        self.assertFalse(result.allowed)
        self.assertIn("service_independent_defect_stop", result.reasons)
        self.assertFalse(app.hass.writes)


class RealRegistryPreStartTests(unittest.IsolatedAsyncioTestCase):
    async def test_isolated_sqlite_review_is_consumed_and_superseded(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import init_battery_registry, upsert_battery, record_service_review
        from application.start_request import StartRequest
        await database.close_db()
        root = tempfile.TemporaryDirectory()
        original = database.DB_PATH
        try:
            database.DB_PATH = str(Path(root.name)/"battery.db")
            await init_battery_registry()
            battery = BatteryIdentity("recorded", BatteryChemistry.AGM, 70, "Maker", "Model")
            await upsert_battery(battery, BatteryLifecycle(), updated_at=100.)
            evidence = ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss", dangerous_defect=True,
                function_reference="external-test-01", history_reference="history-01",
                defect_reference="independent-inspection-01")
            await record_service_review(
                battery.battery_id, intent=ChargeIntent.RECOVERY,
                recipe_scope="default", evidence=evidence, reviewed_at=101.)
            app = _App()
            req = StartRequest(profile="AGM", capacity_ah=70,
                               battery_identity=battery, operator="operator")
            observed = await StartPreflightService(app).evaluate(req)
            self.assertEqual(observed.service_assessment.strategy, ServiceStrategy.STOP)
            self.assertIn("function_assessed", observed.service_assessment.facts)
            self.assertFalse(app.hass.writes)
            # A change in registry revision invalidates the old review as
            # diagnostic evidence; no persistent status is silently reused.
            await upsert_battery(battery, BatteryLifecycle(), updated_at=102.)
            outdated = await StartPreflightService(app).evaluate(req)
            self.assertEqual(outdated.service_assessment.strategy, ServiceStrategy.OBSERVE)
            self.assertNotIn("function_assessed", outdated.service_assessment.facts)
            self.assertIn("stale_or_mismatched_review_not_used", outdated.service_assessment.reasons)
        finally:
            await database.close_db()
            database.DB_PATH = original
            root.cleanup()
