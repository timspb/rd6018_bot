"""Persist pre-reviewed P09/P11 sequence in existing append-only service review.

No new ON/RESERVE authority. All numbers are synthetic test input.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
    latest_service_review,
)
from pb_domain import ChargeIntent
from runtime.charge.strategy.desulfation import DesulfationTarget
from runtime.charge.strategy.recovery_budget_ledger import (
    ExposureReservation, ReservationEntry, ElapsedBounds,
)
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.evidence.reviewed_desulf_alternatives import (
    alternatives_from_document,
)
from tests.test_d08_p11_review_source import P11ReviewedSourceTests
from tests.test_d08_desulf_persisted_review_source import PersistedDesulfReviewTests
from application.desulf_persisted_review_source import inspect_current_desulf_review


class ReviewedAlternativesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture=P11ReviewedSourceTests();fixture.setUp()
        self.fixture=fixture
        # All examples stay inside the fixture's reviewed numeric domain.
        self.alternatives=(
            ReviewedAlternative("cc-reduce-1",DesulfationTarget(14.5,.8),
                                "independent:review:lower-current"),
            ReviewedAlternative("pause-diagnostic",None,fixture.reason),
            ReviewedAlternative("cc-reduce-2",DesulfationTarget(14.1,.7),
                                "independent:review:second-step"),
        )
        self.evidence=replace(fixture.record.evidence,
                              reviewed_desulf_alternatives=self.alternatives)

    def test_strict_validation_rejects_unreviewed_or_out_of_scope_proposals(self):
        valid=self.evidence
        for alternatives in (
            [*self.alternatives],
            (*self.alternatives,self.alternatives[0]),
            (ReviewedAlternative("",DesulfationTarget(14.5,.8),"reference"),),
            (ReviewedAlternative("above",DesulfationTarget(15.1,.8),"reference"),),
            (ReviewedAlternative("over-current",DesulfationTarget(14.1,2.1),"reference"),),
            (ReviewedAlternative("nan",DesulfationTarget(float("nan"),.8),"reference"),),
            (ReviewedAlternative("rest",None,"not-reviewed-P11"),),
            (ReviewedAlternative("empty",DesulfationTarget(14.1,.7),""),),
        ):
            with self.subTest(alternatives=str(alternatives)[:60]),self.assertRaises(ValueError):
                replace(valid,reviewed_desulf_alternatives=alternatives)
        with self.assertRaises(ValueError):
            replace(valid,method_reference="")
        with self.assertRaises(ValueError):
            replace(valid,reviewed_budget=None)
        with self.assertRaises(ValueError):
            replace(valid,desulfation_domain=None)
        with self.assertRaises(ValueError):
            replace(valid,p11_diagnostic_off_reference="")

    def test_strict_schema_rejects_unknown_fields_and_untyped_targets(self):
        for bad in (
            None,"bad",[{}],
            [{"alternative_id":"a","evidence_reference":"ref",
              "target":{"voltage_v":14.0,"current_a":.5,"unexpected":1}}],
            [{"alternative_id":"a","evidence_reference":"ref",
              "target":{"voltage_v":14.0}}],
        ):
            with self.subTest(bad=str(bad)),self.assertRaises(ValueError):
                alternatives_from_document(bad)

    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"battery.db")
        await init_battery_registry()
        await upsert_battery(self.fixture.record.identity,updated_at=100.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.temp.cleanup()

    async def test_real_sqlite_roundtrip_and_persisted_revision_inventory(self):
        battery=self.fixture.record.identity
        review_id=await record_service_review(battery.battery_id,
            intent=ChargeIntent.RECOVERY,recipe_scope="native:reviewed:1",
            evidence=self.evidence,reviewed_at=110.)
        restored=await latest_service_review(battery.battery_id)
        self.assertEqual(restored.review_id,review_id)
        self.assertEqual(restored.evidence.reviewed_desulf_alternatives,self.alternatives)
        self.assertTrue(restored.current)
        binder=PersistedDesulfReviewTests()
        binder.setUp()
        # Match the binding to the new SQLite-generated review ID; the
        # independently reviewed full plan comes from the focused fixture.
        identity=binder.ledger.plan.identity
        identity=replace(identity,review_id=review_id)
        ledger=replace(binder.ledger,plan=replace(binder.ledger.plan,identity=identity))
        # First use the exact full-plan evidence to demonstrate same-source
        # accounting; a mismatched review plan must never be accepted.
        matching=replace(binder.record.evidence,
                         reviewed_desulf_alternatives=self.alternatives)
        await database.close_db()
        # The registry is real; mock only its returned current review to
        # isolate journal replay from physical/native admission.
        current=SimpleNamespace(**{**vars(binder.record),
            "review_id":review_id,"evidence":matching})
        host=SimpleNamespace(**{**vars(binder.host),
            "_service_review_binding":replace(
                binder.host._service_review_binding,review_id=review_id)})
        with patch("battery_registry.latest_service_review",new=AsyncMock(return_value=current)),patch(
                "application.recovery_budget_store.read_budget",
                new=AsyncMock(return_value=(0,ledger))):
            result=await inspect_current_desulf_review(host)
        self.assertEqual(result["status"],"REVIEWED_ONLY")
        self.assertEqual(result["reviewed_alternative_ids"],
                         [a.alternative_id for a in self.alternatives])
        self.assertEqual(result["unspent_alternative_ids"],
                         result["reviewed_alternative_ids"])
        self.assertEqual(result["spent_alternative_ids"],[])
        self.assertFalse(result["next_numeric_exposure_authorized"])
        reservation=ExposureReservation("cc-reduce-1","native:DESULFATION",
            ElapsedBounds("test-epoch",1.,1.,"SYNTHETIC-only"),
            5.,10.,1.,"SYNTHETIC-only bounded exposure")
        active=replace(ledger,entries=(ReservationEntry(reservation),))
        with patch("battery_registry.latest_service_review",new=AsyncMock(return_value=current)),patch(
                "application.recovery_budget_store.read_budget",
                new=AsyncMock(return_value=(1,active))):
            pending=await inspect_current_desulf_review(host)
        self.assertEqual(pending["disposition"],"REASSESS_OFF")
        self.assertTrue(pending["pending_exposure"])
        self.assertEqual(pending["spent_alternative_ids"],["cc-reduce-1"])
        self.assertEqual(pending["unspent_alternative_ids"],
                         ["pause-diagnostic","cc-reduce-2"])
        self.assertFalse(pending["next_numeric_exposure_authorized"])


if __name__=="__main__":
    unittest.main()
