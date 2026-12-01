"""Native current review + existing budget journal: exact reviewed attempts only.

Synthetic fixture input, never a physical OFF witness or permission to reserve.
"""
from dataclasses import replace
from types import SimpleNamespace
import unittest

from runtime.charge.strategy.recovery_budget_ledger import (
    ExposureReservation, ReservationEntry, OffSettlement, ElapsedBounds,
)
from runtime.charge.strategy.desulfation import DesulfationTarget
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.evidence.desulf_attempt_inventory import (
    reconcile_desulf_attempts,
)
from tests.test_d08_desulf_persisted_review_source import PersistedDesulfReviewTests


class NativeDesulfAttemptInventoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture=PersistedDesulfReviewTests()
        fixture.setUp()
        self.fixture=fixture
        self.alternatives=(
            ReviewedAlternative(
                "test-p09-a",DesulfationTarget(14.1,.7),
                "synthetic:reviewed:p09"),
            ReviewedAlternative(
                "test-p11-off",None,fixture.record.evidence.p11_diagnostic_off_reference),
        )
        self.evidence=replace(
            fixture.record.evidence,
            reviewed_desulf_alternatives=self.alternatives,
        )
        self.reviewed=self.evidence.reviewed_budget
        self.phase=self.reviewed.desulfation_phase_ids[0]

    def ledger_entry(self,operation="test-p09-a",phase=None,*,settlement=None):
        reservation=ExposureReservation(
            operation,phase or self.phase,
            ElapsedBounds("test-epoch",1.,1.,"synthetic:origin"),
            5.,10.,1.,"synthetic:reviewed-envelope")
        return ReservationEntry(reservation,settlement)

    def evaluate(self,ledger=None,alternatives=None):
        return reconcile_desulf_attempts(
            ledger if ledger is not None else self.fixture.ledger,
            self.reviewed,
            self.alternatives if alternatives is None else alternatives,
            method_reference=self.evidence.method_reference,
            domain=self.evidence.desulfation_domain,
            p11_reference=self.evidence.p11_diagnostic_off_reference)

    async def read(self,ledger=None):
        return await self.fixture.read(
            record=SimpleNamespace(
                **{**vars(self.fixture.record),"evidence":self.evidence}),
            ledger=self.fixture.ledger if ledger is None else ledger)

    def test_empty_reviewed_ledger_yields_non_executable_inventory(self):
        outcome=self.evaluate()
        self.assertEqual(outcome.status,"REVIEWED_ONLY")
        self.assertEqual(outcome.unspent_ids,("test-p09-a","test-p11-off"))
        self.assertEqual(outcome.spent_ids,())
        self.assertFalse(outcome.next_numeric_exposure_authorized)
        self.assertFalse(outcome.independently_comparable_rest)

    def test_consumed_pending_never_reusable(self):
        ledger=replace(self.fixture.ledger,entries=(self.ledger_entry(),))
        inv=self.evaluate(ledger)
        self.assertEqual(inv.status,"HOLD")
        self.assertEqual(inv.pending_ids,("test-p09-a",))
        self.assertEqual(inv.spent_ids,("test-p09-a",))
        self.assertEqual(inv.unspent_ids,("test-p11-off",))
        self.assertFalse(inv.may_actuate)

    def test_unreviewed_desulf_operation_or_wrong_stage_is_rejected(self):
        for entry in (
            self.ledger_entry("unreviewed-desulf"),
            self.ledger_entry(phase="native:MAIN"),
        ):
            with self.subTest(operation=entry.reservation.operation_id,
                              phase=entry.reservation.phase_id):
                inv=self.evaluate(
                    replace(self.fixture.ledger,entries=(entry,)))
                self.assertEqual(inv.status,"HOLD")
                self.assertEqual(
                    inv.reason,"desulf_operation_phase_or_review_mismatch")

    def test_false_off_receipt_and_reused_candidate_cannot_be_approved(self):
        res=self.ledger_entry().reservation
        bogus=OffSettlement(
            res.operation_id,
            ElapsedBounds("test-epoch",2.,2.,"synthetic:fake-off"),
            False,"synthetic:fake-off")
        inv=self.evaluate(replace(
            self.fixture.ledger,
            entries=(ReservationEntry(res,bogus),)))
        self.assertEqual(inv.status,"HOLD")
        self.assertEqual(inv.reason,"desulf_off_settlement_unqualified")
        replay=replace(self.fixture.ledger,entries=(
            self.ledger_entry(),
            self.ledger_entry(),
        ))
        self.assertEqual(self.evaluate(replay).status,"HOLD")

    def test_structurally_settled_receipt_only_describes_prior_off_not_rest(self):
        res=self.ledger_entry().reservation
        proof=OffSettlement(
            res.operation_id,
            ElapsedBounds("test-epoch",3.,3.,"synthetic:off-bound"),
            True,"synthetic:off-reference",
            receipt_key="synthetic:unique-off",
            request_started_elapsed_s=1.)
        ledger=replace(self.fixture.ledger,entries=(
            ReservationEntry(res,proof),))
        inv=self.evaluate(ledger)
        self.assertEqual(inv.status,"REVIEWED_ONLY")
        self.assertEqual(inv.verified_off_ids,("test-p09-a",))
        self.assertEqual(inv.unspent_ids,("test-p11-off",))
        self.assertFalse(inv.independently_comparable_rest)
        self.assertFalse(inv.next_numeric_exposure_authorized)

    async def test_settled_prior_operation_requires_reassessment_not_auto_resume(self):
        res=self.ledger_entry().reservation
        proof=OffSettlement(
            res.operation_id,
            ElapsedBounds("test-epoch",3.,3.,"synthetic:off-bound"),
            True,"synthetic:off-reference",
            receipt_key="synthetic:unique-off",
            request_started_elapsed_s=1.)
        report=await self.read(replace(self.fixture.ledger,entries=(
            ReservationEntry(res,proof),)))
        self.assertEqual(report["status"],"REVIEWED_ONLY")
        self.assertEqual(report["disposition"],"REASSESS_OFF")
        self.assertEqual(report["desulf_attempt_inventory"][
            "verified_off_alternative_ids"],["test-p09-a"])
        self.assertFalse(report["independent_rest_comparable"])
        self.assertFalse(report["next_numeric_exposure_authorized"])

    async def test_real_runtime_projection_reports_pending_and_foreign_review(self):
        clean=await self.read()
        self.assertEqual(clean["desulf_attempt_inventory"]["status"],
                         "REVIEWED_ONLY")
        self.assertEqual(clean["unspent_alternative_ids"],
                         ["test-p09-a","test-p11-off"])
        pending=await self.read(replace(
            self.fixture.ledger,entries=(self.ledger_entry(),)))
        self.assertEqual(pending["status"],"HOLD")
        self.assertEqual(pending["disposition"],"REASSESS_OFF")
        self.assertTrue(pending["pending_exposure"])
        self.assertEqual(pending["desulf_attempt_inventory"]["status"],"HOLD")
        self.assertEqual(pending["desulf_attempt_inventory"]["pending_operation_ids"],
                         ["test-p09-a"])
        self.assertFalse(pending["may_actuate"])
        foreign=await self.read(replace(self.fixture.ledger,entries=(
            self.ledger_entry("foreign-desulf"),)))
        self.assertEqual(foreign["status"],"HOLD")
        self.assertIn("desulf_operation_phase_or_review_mismatch",
                      foreign["reason"])
        self.assertFalse(foreign["next_numeric_exposure_authorized"])


if __name__=="__main__":
    unittest.main()
