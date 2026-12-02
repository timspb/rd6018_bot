"""Practical post-OFF service guidance from exact current manufacturer review.

Uses the original virtual execution owner, not a second charger actuator.
"""
from __future__ import annotations

from copy import deepcopy
import unittest

from application.main_finish_terminal_guidance import main_terminal_next_step
from tests.test_d08_normal_terminal_off_receipt import NormalTerminalOffReceiptTests


class ModelFinishGuidanceTests(unittest.TestCase):
    def actions(self, status=None):
        review = dict(
            status=status, manufacturer_finish_complete=False,
            physical_off_proven=False, electrical_profile_complete=True,
            may_actuate=False,
        )
        return {"service_followup": {"model_finish_review": review}}

    def test_exact_model_finishes_have_distinct_actionable_guidance(self):
        cases = (
            ("REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING", "MAIN_ONLY"),
            ("SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE", "NOT been executed"),
            ("MODEL_METHOD_UNESTABLISHED", "unestablished"),
        )
        for status, phrase in cases:
            with self.subTest(status=status):
                rendered = main_terminal_next_step(self.actions(status))
                self.assertIn(phrase, rendered)
                self.assertIn("Native R18", rendered)
                self.assertIn("NOT certified", rendered)

    def test_absent_and_unsafe_review_cannot_claim_model_finished(self):
        for item in ({}, {"service_followup": {}},
                     {"service_followup": {"model_finish_review": []}}):
            with self.subTest(item=item):
                self.assertIn("NOT certified", main_terminal_next_step(item))
        for key in ("manufacturer_finish_complete", "may_actuate",
                    "physical_off_proven"):
            with self.subTest(key=key):
                candidate = deepcopy(self.actions(
                    "SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE"))
                candidate["service_followup"]["model_finish_review"][key] = True
                text = main_terminal_next_step(candidate)
                self.assertIn("not currently verified", text)
                self.assertNotIn("NOT been executed", text)


class ModelFinishPhysicalOffIntegrationTests(NormalTerminalOffReceiptTests):
    """Inherit the real virtual-Esp OFF tests, add next-step routing proof."""

    async def test_real_native_off_confirmation_notifies_reviewed_next_step(self):
        for status, expected in (
            ("SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE", "NOT been executed"),
            ("REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING", "MAIN_ONLY"),
            ("MODEL_METHOD_UNESTABLISHED", "unestablished"),
        ):
            with self.subTest(status=status):
                actions=self.actions()
                actions["service_followup"]["model_finish_review"]={
                    "status":status,
                    "may_actuate":False,
                    "manufacturer_finish_complete":False,
                    "physical_off_proven":False,
                    "electrical_profile_complete":True,
                }
                # Preserve the canonical independent owner and real post-OFF
                # witness per virtual session, without a second output owner.
                self.esp.rd.writes.clear()
                self.notifications.clear()
                self.logs.clear()
                self.esp.arm_managed()
                await self.esp.turn_on()
                self.esp.rd.writes.clear()
                await self.execute(actions)
                self.assertEqual(self.esp.rd.writes,[(18,0)])
                self.assertEqual(len(self.notifications),1)
                self.assertIn(expected,self.notifications[0][0][0])
                self.assertIn("TERMINAL_OFF_CONFIRMED",self.logs[0][-1])
