"""Operator selects battery, reads actual D18 before/after Qout from existing registry.

The message handler is registered in the production Telegram router. Real
temporary SQLite holds synthetic fully reviewed D18 samples, no physical I/O.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import database
from battery_registry import (
    init_battery_registry, upsert_battery, get_battery, latest_service_review,
)
from pb_domain import BatteryIdentity, BatteryChemistry
from runtime.discharge.offline_monitor import DischargeAttempt
from tests.test_d18_capacity_functional_evidence import terminal, review
from application.service_discharge_capacity_pair import (
    CapacityPairReview, record_reviewed_capacity_pair,
)
from runtime.ui.telegram.service_assessment_view import (
    render_capacity_pair_summary,
)
from runtime.ui.telegram import battery_selection
from test_recipe_real_callback_chain import _Message, _Call
from runtime import production_runtime


class ActualCapacityTelegramCardTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp = tempfile.TemporaryDirectory()
        self.old = database.DB_PATH
        database.DB_PATH = str(Path(self.temp.name) / "registry.sqlite")
        await init_battery_registry()
        self.identity = BatteryIdentity("synthetic:70Ah", BatteryChemistry.EFB,
                                        70., "Synthetic Maker", "Model")
        await upsert_battery(self.identity, updated_at=100.)
        self.before = terminal()
        self.after = terminal(longer=True)
        self.after = replace(
            self.after, attempt=replace(self.after.attempt,
                                        session_id="offline:after-attempt"))
        self.id = 778133
        self.original = battery_selection._selected_battery.get(self.id)
        self.handler = next(h.callback for h in
            production_runtime.router.observers["message"].handlers
            if h.callback.__name__ == "battery_capacity_handler")

    async def asyncTearDown(self):
        if self.original is None:
            battery_selection._selected_battery.pop(self.id, None)
        else:
            battery_selection._selected_battery[self.id] = self.original
        await database.close_db()
        database.DB_PATH = self.old
        self.temp.cleanup()

    async def persist_pair(self):
        return await record_reviewed_capacity_pair(
            before=self.before,
            before_review=review(
                self.before, completed_at_s=1000.,
                observation_reference="fake:independent:before"),
            after=self.after,
            after_review=review(
                self.after, completed_at_s=3000.,
                observation_reference="fake:independent:after"),
            comparison=CapacityPairReview(
                treatment_completed_at_s=2000.,
                treatment_reference="fake:actual-finished-treatment",
                review_reference="fake:qualified-review",
                minimum_meaningful_gain_ah=.001,
                required_usable_capacity_ah=None,
                max_temperature_difference_c=2.,
            ),
            reviewed_at_s=3200.,
        )

    async def send(self, allowed=True):
        message=_Message()
        message.text="/battery_capacity"
        message.from_user=SimpleNamespace(id=self.id)
        with patch.object(production_runtime, "_check_chat_and_respond",
                          return_value=allowed):
            await self.handler(message)
        return message.sent

    async def test_real_registrys_qout_is_read_from_selected_battery_without_ids(self):
        await self.persist_pair()
        current=await latest_service_review(self.identity.battery_id)
        self.assertTrue(current.current)
        self.assertEqual(current.evidence.functional_comparison.before.metric.value,
                         "available_capacity_ah")
        battery_selection._selected_battery[self.id] = await get_battery(
            self.identity.battery_id)
        sent=await self.send()
        self.assertEqual(len(sent),1)
        message, kwargs=sent[0]
        self.assertIn("Measured available capacity (Qout)",message)
        self.assertIn("Before:",message)
        self.assertIn("After:",message)
        self.assertIn("Possible gain interval",message)
        self.assertIn("SUPPORTED",message)
        self.assertIn("Next service decision",message)
        self.assertIn("not C20/SOH/CCA",message)
        self.assertIn("not independently reviewed",message)
        self.assertNotIn("fake:independent:before",message)
        self.assertEqual(kwargs["parse_mode"].value, "HTML")

    async def test_service_goal_capacity_button_uses_same_actual_registry_pair(self):
        await self.persist_pair()
        battery_selection._selected_battery[self.id] = await get_battery(
            self.identity.battery_id)
        handler=next(h.callback for h in
            production_runtime.router.observers["callback_query"].handlers
            if h.callback.__name__ == "battery_program_choice")
        call=_Call("battery_service:history",self.id)
        with patch.object(production_runtime,"_check_chat_and_respond",
                          return_value=True):
            await handler(call)
        self.assertEqual(len(call.acks),1)
        self.assertEqual(len(call.message.sent),1)
        content,options=call.message.sent[0]
        self.assertIn("Measured available capacity (Qout)",content)
        self.assertIn("Before:",content)
        self.assertIn("After:",content)
        self.assertIn("Next service decision",content)
        self.assertIn("not C20/SOH/CCA",content)
        self.assertNotIn("fake:independent:before",content)
        callbacks=[b.callback_data
                   for row in options["reply_markup"].inline_keyboard
                   for b in row]
        self.assertIn("battery_service:history",callbacks)
        self.assertNotIn("v2_bat_intent_capacity",callbacks)

    async def test_missing_review_and_missing_selection_are_not_fabricated(self):
        battery_selection._selected_battery[self.id] = await get_battery(
            self.identity.battery_id)
        sent=await self.send()
        self.assertIn("No current reviewed capacity pair",sent[0][0])
        battery_selection._selected_battery.pop(self.id, None)
        sent=await self.send()
        self.assertIn("Select a registered battery",sent[0][0])

    async def test_d18_gain_never_hides_prior_danger_or_ordinary_charge_no_need(self):
        from battery_registry import record_service_review
        from pb_domain import ChargeIntent
        from runtime.charge.evidence.service_assessment import (
            ServiceReviewEvidence, FunctionalAssessment)
        await record_service_review(
            self.identity.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default", reviewed_at=500.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                dangerous_defect=True,defect_reference="independent:danger-check",
                ordinary_charge_needed=False,
                charge_need_reference="independent:no-charge-need"))
        await self.persist_pair()
        battery_selection._selected_battery[self.id] = await get_battery(
            self.identity.battery_id)
        text=(await self.send())[0][0]
        self.assertIn("SUPPORTED",text)
        self.assertIn("DANGEROUS DEFECT DOCUMENTED",text)
        self.assertIn("NOT ESTABLISHED",text)

    async def test_stale_review_not_shown_even_if_it_contains_old_qout(self):
        await self.persist_pair()
        await upsert_battery(replace(self.identity, model="updated"),
                             updated_at=4000.)
        stored=await latest_service_review(self.identity.battery_id)
        self.assertIsNot(stored.current,True)
        self.assertEqual(render_capacity_pair_summary(stored),
                         "No current reviewed capacity pair.")

    async def test_acl_does_not_expose_capacity_review(self):
        await self.persist_pair()
        battery_selection._selected_battery[self.id] = await get_battery(
            self.identity.battery_id)
        self.assertEqual(await self.send(allowed=False),[])


if __name__=="__main__":
    unittest.main()
