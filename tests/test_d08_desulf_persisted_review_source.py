"""Current reviewed SQLite data is read-only advice, never physical admission."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import unittest

from application.desulf_persisted_review_source import inspect_current_desulf_review
from tests.test_d08_p11_review_source import P11ReviewedSourceTests
from tools.d08_native_scientific_emulator import _synthetic_plan
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan


class PersistedDesulfReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture=P11ReviewedSourceTests();fixture.setUp()
        self.fixture=fixture
        identity=replace(_synthetic_plan().plan.identity,
            session_id=fixture.binding.session_id,battery_id=fixture.binding.battery_id,
            review_id=fixture.binding.review_id,recipe_scope=fixture.binding.scope,
            recipe_digest=fixture.selection.content_sha256)
        plan=replace(_synthetic_plan().plan,identity=identity)
        self.ledger=replace(_synthetic_plan(),plan=plan)
        reviewed=ReviewedBudgetPlan(
            fixture.selection.content_sha256,plan.program,plan.phases,
            ("native:DESULFATION",),"independent:synthetic-reviewed-budget")
        evidence=replace(fixture.record.evidence,
                         desulfation_domain=plan.phases[2].limits.domain,
                         domain_reference=plan.phases[2].limits.domain.evidence_reference,
                         reviewed_budget=reviewed)
        self.record=replace(fixture.record,evidence=evidence) if hasattr(
            fixture.record,"__dataclass_fields__") else SimpleNamespace(
            **{**vars(fixture.record),"evidence":evidence})
        self.host=SimpleNamespace(
            _service_review_binding=fixture.binding,
            _native_recipe_session_selection=fixture.selection,
            _v2_trace_session_id=fixture.binding.session_id,
            _v2_battery_id=fixture.binding.battery_id,
            battery_type=fixture.selection.profile)

    async def read(self,*,record=None,ledger=None,host=None):
        with patch("battery_registry.latest_service_review",new=AsyncMock(
                return_value=self.record if record is None else record)),patch(
                "application.recovery_budget_store.read_budget",new=AsyncMock(
                return_value=(0,self.ledger if ledger is None else ledger))):
            return await inspect_current_desulf_review(host or self.host)

    async def test_independent_comparison_is_reported_as_prior_treatment_only(self):
        from tests.test_d08_functional_comparison import evidence
        pair=evidence()
        pair=replace(pair,before=replace(pair.before,battery_id="battery"),
                     after=replace(pair.after,battery_id="battery"))
        reviewed=replace(self.record.evidence,functional_comparison=pair)
        current=SimpleNamespace(**{**vars(self.record),"evidence":reviewed})
        result=await self.read(record=current)
        outcome=result["completed_treatment_functional_outcome"]
        self.assertEqual(outcome["status"],"COMPARABLE")
        self.assertEqual(outcome["function"],"ADEQUATE")
        self.assertEqual(outcome["effect"],"SUPPORTED")
        self.assertEqual(outcome["gain_lower"],8.)
        self.assertTrue(outcome["historical_treatment_only"])
        self.assertFalse(outcome["usable_for_current_active_exposure"])
        self.assertFalse(outcome["independent_rest_comparable"])
        self.assertFalse(result["next_numeric_exposure_authorized"])
        # An independently measured prior treatment must not become a fresh
        # causal success claim for the currently active recovery attempt.
        self.assertEqual(result["disposition"],"OBSERVE")
        unrelated=replace(pair,after=replace(pair.after,
                                              method_reference="different"))
        mismatched=SimpleNamespace(**{**vars(self.record),"evidence":
            replace(self.record.evidence,functional_comparison=unrelated)})
        unqualified=await self.read(record=mismatched)
        self.assertEqual(unqualified["completed_treatment_functional_outcome"]["status"],
                         "INCOMPARABLE")
        self.assertEqual(unqualified["completed_treatment_functional_outcome"]["effect"],
                         "UNKNOWN")

    async def test_real_review_and_full_begin_ledger_are_review_only(self):
        result=await self.read()
        self.assertEqual(result["status"],"REVIEWED_ONLY")
        self.assertEqual(result["review_id"],7)
        self.assertEqual(result["budget_revision"],0)
        self.assertTrue(result["p11_diagnostic_reviewed"])
        self.assertFalse(result["may_actuate"])
        self.assertFalse(result["next_numeric_exposure_authorized"])
        self.assertFalse(result["live_input_qualified"])

    async def test_foreign_review_and_invalid_journal_never_qualify(self):
        cases=(
            dict(record=SimpleNamespace(**{**vars(self.record),"current":False})),
            dict(ledger=replace(self.ledger,invalid_reason="lost_OFF")),
            dict(ledger=replace(self.ledger,reviewed=False)),
            dict(host=SimpleNamespace(**{**vars(self.host),"_v2_battery_id":"foreign"})),
        )
        for kw in cases:
            with self.subTest(case=list(kw)):
                result=await self.read(**kw)
                self.assertEqual(result["status"],"HOLD")
                self.assertFalse(result["may_actuate"])


if __name__=="__main__":
    unittest.main()
