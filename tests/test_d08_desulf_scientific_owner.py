"""One DESULF stage owner presents an optional synthetic P01-P12 candidate.

No new physical authority or state owner; all numerical examples are fake.
"""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import unittest

from application.charge_session_tick import run_charge_session_tick
from runtime.charge.evidence.desulf_adaptive_projection import (
    DesulfScientificSnapshot, project_current_desulf_science,
)
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.strategy.desulfation import DesulfationTarget
from tests.test_d08_adaptive_desulf_sequence import AdaptiveDesulfSequenceTests
from tests.test_d08_p11_review_source import P11ReviewedSourceTests
from tests.test_d08_desulf_response_owner import DesulfResponseOwnerIntegrationTests
from recovery_policy import RecoveryDecision


class ScientificOwnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scientific=AdaptiveDesulfSequenceTests();scientific.setUp()
        reviewed=P11ReviewedSourceTests();reviewed.setUp()
        self.scientific=scientific
        self.reviewed=reviewed
        identity=replace(scientific.ledger.plan.identity,
            session_id=reviewed.binding.session_id,
            battery_id=reviewed.binding.battery_id,
            review_id=reviewed.binding.review_id,
            recipe_scope=reviewed.binding.scope,
            recipe_digest=reviewed.selection.content_sha256)
        self.ledger=replace(scientific.ledger,
            plan=replace(scientific.ledger.plan,identity=identity),
            reviewed=True)
        self.context=replace(scientific.context,cc_working_boundary=True,
            alternatives=(ReviewedAlternative("lower-i",
                DesulfationTarget(14.5,.8),"SYNTHETIC-only reviewed lower I"),))
        self.host=SimpleNamespace(
            _v2_trace_session_id=reviewed.binding.session_id,
            _v2_battery_id=reviewed.binding.battery_id,
            _service_review_binding=reviewed.binding,
            _native_recipe_session_selection=reviewed.selection,
        )
        self.host._desulf_scientific_snapshot=DesulfScientificSnapshot(
            self.context,scientific.exposure,self.ledger)

    def test_scientific_candidate_projects_without_actuator_authority(self):
        result=project_current_desulf_science(self.host)
        self.assertEqual(result["disposition"],"CANDIDATE")
        self.assertEqual(result["rule"],"P09")
        self.assertEqual(result["alternative_id"],"lower-i")
        self.assertEqual(result["source"],"SYNTHETIC_OFFLINE")
        self.assertFalse(result["may_actuate"])
        self.assertFalse(result["live_input_qualified"])

    def test_stale_review_foreign_ledger_and_unavailable_source_fail_closed(self):
        for changed in (
            dict(_v2_trace_session_id="other-session"),
            dict(_v2_battery_id="other-battery"),
            dict(_native_recipe_session_selection=None),
            dict(_desulf_scientific_snapshot=replace(
                self.host._desulf_scientific_snapshot,source="live_native")),
            dict(_desulf_scientific_snapshot=replace(
                self.host._desulf_scientific_snapshot,
                ledger=replace(self.ledger,invalid_reason="unknown_off"))),
        ):
            with self.subTest(changed=str(changed)[:80]):
                host=SimpleNamespace(**{**vars(self.host),**changed})
                result=project_current_desulf_science(host)
                self.assertNotEqual(result["disposition"],"CANDIDATE")
                self.assertFalse(result["may_actuate"])
        self.assertIsNone(project_current_desulf_science(SimpleNamespace()))

    async def test_real_charge_tick_includes_same_scientific_advice_in_trace(self):
        fixture=DesulfResponseOwnerIntegrationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        host=fixture.host(signal=RecoveryDecision.CONTINUE)
        host._v2_trace_session_id=self.reviewed.binding.session_id
        host._v2_battery_id=self.reviewed.binding.battery_id
        host._service_review_binding=self.reviewed.binding
        host._native_recipe_session_selection=self.reviewed.selection
        host._desulf_scientific_snapshot=self.host._desulf_scientific_snapshot
        now=10100.
        with patch("application.charge_session_tick.time.time",return_value=now):
            actions=await run_charge_session_tick(host,voltage=16.3,
                current=.5,temp_ext=25.,is_cv=True,ah=12.,
                output_is_on=True,is_cc=False)
        candidate=actions["desulf_scientific_candidate"]
        self.assertEqual(candidate["alternative_id"],"lower-i")
        self.assertEqual(candidate["rule"],"P09")
        self.assertEqual(actions["recovery_shadow"]["trace_point"][
            "desulf_scientific_candidate"],candidate)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("turn_on",actions)
        self.assertFalse(candidate["may_actuate"])

    async def test_real_charge_tick_exposes_current_persisted_review_read_only(self):
        fixture=DesulfResponseOwnerIntegrationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        host=fixture.host(signal=RecoveryDecision.CONTINUE)
        host._v2_trace_session_id=self.reviewed.binding.session_id
        host._v2_battery_id=self.reviewed.binding.battery_id
        host._service_review_binding=self.reviewed.binding
        host._native_recipe_session_selection=self.reviewed.selection
        status={"source":"CURRENT_REVIEW_AND_BUDGET_SQLITE",
                "status":"REVIEWED_ONLY","reason":"source_only",
                "may_actuate":False,"next_numeric_exposure_authorized":False}
        with patch("application.charge_session_tick.time.time",return_value=10100.),patch(
                "application.desulf_persisted_review_source.inspect_current_desulf_review",
                new=unittest.mock.AsyncMock(return_value=status)):
            actions=await run_charge_session_tick(host,voltage=16.3,
                current=.5,temp_ext=25.,is_cv=True,ah=12.,
                output_is_on=True,is_cc=False)
        self.assertEqual(actions["desulf_persisted_review"],status)
        self.assertEqual(actions["recovery_shadow"]["trace_point"][
            "desulf_persisted_review"],status)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("turn_on",actions)

    async def asyncTearDown(self):
        import database
        await database.close_db()


if __name__=="__main__":
    unittest.main()
