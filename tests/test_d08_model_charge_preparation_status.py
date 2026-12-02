"""Independent D08/D18 capacity-preparation readiness; pure no-actuation logic."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from battery_registry import StoredServiceReview
from pb_domain import BatteryChemistry, BatteryCondition, BatteryIdentity, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence,
)
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement, ManufacturerFinishReview,
)
from application.service_charge_preparation_status import (
    ChargePreparationStatus, assess_charge_preparation,
)
from application.service_charge_preparation_query import query_selected_charge_preparation
from runtime.ui.telegram.charge_preparation_view import render_charge_preparation_status


class ChargePreparationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.battery = BatteryIdentity("synthetic:ca", BatteryChemistry.CA_CA,
                                       72., "Synthetic", "Model-7")
        self.finish = ManufacturerFinishReview(
            "Synthetic", "Model-7", BatteryChemistry.CA_CA,
            "manual:synthetic:edition-7", FinishRequirement.MAIN_ONLY, "edition-7",
        )
        self.review = StoredServiceReview(
            review_id=7, identity=self.battery, condition=BatteryCondition.UNKNOWN,
            reviewed_at=900., intent=ChargeIntent.NORMAL, recipe_scope="default",
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN, history_kind="unknown",
                dangerous_defect=None, manufacturer_finish_review=self.finish,
            ), current=True,
        )
        self.session = {
            "stage": "Done", "profile": "Ca/Ca",
            "v2_battery_id": self.battery.battery_id,
            "v2_trace_session_id": "s1", "terminal_session_id": "s1",
            "v2_trace_started_at": 1000.,
            "v2_intent": ChargeIntent.NORMAL.value,
            "v2_authoritative": True,
            "completion_kind": "terminal", "output_intent": "off",
            "saved_at": 1600.,
            "normal_terminal_off_observed_v1": {
                "version": 1, "session_id": "s1",
                "battery_id": self.battery.battery_id,
                "source": "execution_port_native_r18_off",
                "off_witness": "execution-port-off:simulated-native-proof",
                "observed_at_s": 1601.,
                "model_full_charge_qualified": False,
                "postcharge_rest_qualified": False,
                "authorizes_next_stage": False,
            },
        }

    def check_hold(self, result, status):
        self.assertEqual(result.status, status)
        self.assertFalse(result.full_model_charge_qualified)
        self.assertFalse(result.postcharge_rest_qualified)
        self.assertFalse(result.capacity_discharge_authorized)
        formatted = render_charge_preparation_status(result)
        self.assertIn("НЕ КВАЛИФИЦИРОВАН", formatted)
        self.assertIn("НЕ РАЗРЕШЁН", formatted)
        self.assertNotIn("START", formatted)

    async def test_typed_status_never_becomes_an_authorization(self):
        for keyword in (
            "full_model_charge_qualified", "postcharge_rest_qualified",
            "capacity_discharge_authorized",
        ):
            with self.subTest(keyword=keyword):
                with self.assertRaisesRegex(ValueError, "cannot_grant"):
                    ChargePreparationStatus(
                        self.battery.battery_id, "MAIN_ONLY", "synthetic",
                        **{keyword: True},
                    )

    async def test_real_model_review_main_only_does_not_make_capacity_ready(self):
        reviewed = assess_charge_preparation(
            self.battery, self.session, self.review,
        )
        self.check_hold(reviewed, "MODEL_MAIN_ONLY_REQUIRES_INDEPENDENT_ACCEPTANCE")
        self.assertTrue(reviewed.terminal_off_historically_witnessed)
        self.assertEqual(reviewed.manufacturer_finish_requirement, "MAIN_ONLY")
        self.assertIn("manual:synthetic", render_charge_preparation_status(reviewed))

    async def test_finish_requires_independent_execution_not_main_off(self):
        new = replace(self.review, evidence=replace(
            self.review.evidence, manufacturer_finish_review=replace(
                self.finish, requirement=FinishRequirement.SEPARATE_FINISH_REQUIRED)))
        result = assess_charge_preparation(self.battery, self.session, new)
        self.check_hold(result, "SEPARATE_FINISH_NOT_OBSERVED")
        self.assertTrue(result.terminal_off_historically_witnessed)

    async def test_missing_stale_late_or_foreign_reviews_fail_closed(self):
        for review in (None, replace(self.review, current=False),
                       replace(self.review, reviewed_at=1010.),
                       replace(self.review, intent=ChargeIntent.RECOVERY),
                       replace(self.review, recipe_scope="native:old:2"),
                       replace(self.review, identity=replace(self.battery, model="Other"))):
            with self.subTest(review=review):
                result = assess_charge_preparation(self.battery, self.session, review)
                self.assertIn(result.status, ("MODEL_REVIEW_MISSING",
                                               "RECIPE_REVIEW_MISMATCH"))
                self.check_hold(result, result.status)

    async def test_native_recipe_snapshot_must_match_exact_reviewed_scope(self):
        session = {**self.session, "native_recipe_selection_v1": {
            "name": "synthetic", "version": 1,
        }}
        result = assess_charge_preparation(self.battery, session, self.review)
        self.check_hold(result, "RECIPE_BINDING_INVALID")
        self.assertTrue(result.terminal_off_historically_witnessed)

    async def test_terminal_receipt_does_not_apply_to_foreign_or_unfinished(self):
        for mutation, expected in (
            ({"v2_battery_id": "someone-else"}, "NO_MATCHED_SESSION"),
            ({"stage": "Main Charge"}, "MAIN_NOT_REVIEWABLY_FINISHED"),
            ({"completion_kind": "storage"}, "MAIN_NOT_REVIEWABLY_FINISHED"),
            ({"output_intent": "on"}, "MAIN_NOT_REVIEWABLY_FINISHED"),
            ({"v2_authoritative": False}, "MAIN_NOT_REVIEWABLY_FINISHED"),
            ({"profile": "AGM"}, "PROFILE_BATTERY_MISMATCH"),
            ({"normal_terminal_off_observed_v1": None}, "OFF_WITNESS_MISSING"),
            ({"normal_terminal_off_observed_v1": {
                **self.session["normal_terminal_off_observed_v1"],
                "session_id": "other"}}, "OFF_WITNESS_INVALID"),
            ({"normal_terminal_off_observed_v1": {
                **self.session["normal_terminal_off_observed_v1"],
                "model_full_charge_qualified": True}}, "OFF_WITNESS_INVALID"),
        ):
            with self.subTest(mutation=mutation):
                result=assess_charge_preparation(
                    self.battery, {**self.session, **mutation}, self.review)
                self.check_hold(result, expected)
                if expected == "NO_MATCHED_SESSION":
                    self.assertFalse(result.terminal_off_historically_witnessed)

    async def test_query_only_reads_matching_session_and_current_review(self):
        with tempfile.TemporaryDirectory() as folder:
            session_file = Path(folder) / "charge_session.json"
            registry = SimpleNamespace(latest_service_review=AsyncMock(
                return_value=self.review))
            missing = await query_selected_charge_preparation(
                self.battery, session_file=session_file, registry=registry)
            self.check_hold(missing, "NO_SESSION")
            registry.latest_service_review.assert_not_awaited()
            self.assertFalse(session_file.exists())

            session_file.write_text(json.dumps(self.session), encoding="utf-8")
            selected = await query_selected_charge_preparation(
                self.battery, session_file=session_file, registry=registry)
            self.check_hold(selected, "MODEL_MAIN_ONLY_REQUIRES_INDEPENDENT_ACCEPTANCE")
            registry.latest_service_review.assert_awaited_once_with(self.battery.battery_id)
            before=session_file.read_bytes()
            self.assertEqual(session_file.read_bytes(), before)

            bad = {**self.session, "v2_battery_id": "another"}
            session_file.write_text(json.dumps(bad), encoding="utf-8")
            registry.latest_service_review.reset_mock()
            wrong = await query_selected_charge_preparation(
                self.battery, session_file=session_file, registry=registry)
            self.check_hold(wrong, "NO_MATCHED_SESSION")
            registry.latest_service_review.assert_not_awaited()
            self.assertEqual(json.loads(session_file.read_text()), bad)


if __name__ == "__main__":
    unittest.main()
