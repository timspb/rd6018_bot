"""D34.8 — original DESULF positive edge ARM→Step→OFF→CLEAR, no new actuator.

Native edge is a virtual command-deadline witness only. The physical OFF
upper bound comes from the independently simulated original source; an ESP
watchdog by itself cannot certify real through-OFF containment.
"""
from __future__ import annotations

from dataclasses import replace

from application.research_desulf_existing_owner import (
    OriginalDesulfBudgetSource, OriginalDesulfBudgetBootstrap,
)
from application.research_desulf_edge_deadline import reserve_edge_deadline_ms
from application.recovery_budget_store import read_budget
from tests.test_d34_one_start_original_desulf_budget import OriginalDesulfOneStart


class OriginalDesulfEdgeDeadlineAcceptance(OriginalDesulfOneStart):

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.edge_actions = []
        self.edge = {
            "source": "esp_native_api", "armed": False, "tripped": False,
            "request_id": "", "generation": 2, "connection_generation": 8,
            "remaining_s": 0.0,
        }
        self.edge_arm_no_ack = False
        self.edge_clear_no_ack = False
        self.edge_live_stale = False
        port = self.app.execution_port
        port.execute_model_finish_watchdog_action = self.edge_action
        port.read_model_finish_watchdog = self.edge_read
        self.app._research_desulf_budget_source = OriginalDesulfBudgetSource(
            port, self.prepare_edge_budget, edge_deadline_required=True)

    def prepare_edge_budget(self, **kwargs):
        original = self.prepare_original_budget(**kwargs)
        return replace(
            original, physical_off_upper_s=12.,
            physical_containment_reference="physical-edge:virtual-sealed-clock")

    async def edge_action(self, *, action, request_id, budget_ms=None):
        self.edge_actions.append((action, request_id, budget_ms))
        if action == "arm":
            if self.edge_arm_no_ack:
                return None
            self.edge.update(
                armed=True, request_id=request_id, remaining_s=budget_ms / 1000.,
                generation=self.edge["generation"] + 1)
        elif action == "clear":
            if self.edge_clear_no_ack:
                return None
            if (request_id != self.edge["request_id"]
                    or not self.edge["armed"]):
                return None
            self.edge.update(
                armed=False, remaining_s=0.,
                generation=self.edge["generation"] + 1)
        else:
            raise AssertionError("Unexpected watchdog action")
        return dict(self.edge)

    async def edge_read(self):
        return None if self.edge_live_stale else dict(self.edge)

    async def test_real_original_step_budget_with_single_edge_arm_and_clear(self):
        host = await self.start_accepted()
        self.assertEqual(self.edge_actions, [])
        self.assertEqual(await self.tick(101., output=False), {})
        self.assertEqual(len(self.edge_actions), 1)
        self.assertEqual(self.edge_actions[0][0], "arm")
        self.assertEqual(self.edge_actions[0][2], 137000)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical], ["enable"])
        self.assertEqual(await self.tick(104., output=True, current=.5), {})
        self.assertEqual(await self.tick(105., output=False), {})
        _, ledger = await read_budget(
            host._research_stage_binding.reviewed_budget.identity)
        self.assertIsNotNone(ledger.retirement)
        self.assertEqual(len(self.edge_actions), 1)
        moved = await self.tick(106., output=False)
        self.assertIn("reviewed_desulf -> rest", moved.get("log_event", ""))
        self.assertEqual([x[0] for x in self.edge_actions], ["arm", "clear"])
        self.assertEqual(self.edge_actions[0][1], self.edge_actions[1][1])
        self.assertFalse(self.edge["armed"])
        self.assertIsNotNone(host._research_desulf_completed)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical],
            ["enable", "off", "off"])
        self.assertEqual(host._research_sequence_cursor.position, 2)

    async def test_failed_arm_stops_before_first_set_and_never_retries(self):
        self.edge_arm_no_ack = True
        host = await self.start_accepted()
        failed = await self.tick(101., output=False)
        self.assertIn("RESEARCH_STOP", failed["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(len(self.edge_actions), 1)
        self.assertIsNone(host._research_desulf_completed)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"), 0)
        await self.tick(102., output=False)
        self.assertEqual(len(self.edge_actions), 1)

    async def test_lost_native_watchdog_triggers_original_off_and_halt(self):
        host = await self.start_accepted()
        await self.tick(101., output=False)
        self.edge_live_stale = True
        failed = await self.tick(104., output=True, current=.5)
        self.assertIn("RESEARCH_STOP", failed["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(len(self.edge_actions), 1)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"), 1)
        self.assertIn("containment_off", [
            x[0] for x in self.app.execution_port.physical])
        self.assertIsNone(host._research_desulf_completed)

    async def test_uncertain_clear_never_completes_d18_treatment(self):
        host = await self.start_accepted()
        await self.tick(101., output=False)
        await self.tick(104., output=True, current=.5)
        await self.tick(105., output=False)
        self.edge_clear_no_ack = True
        failed = await self.tick(106., output=False)
        self.assertIn("RESEARCH_STOP", failed["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual([x[0] for x in self.edge_actions], ["arm", "clear"])
        self.assertIsNone(host._research_desulf_completed)
        self.assertEqual(host._research_sequence_cursor.position, 1)

    async def test_missing_independent_physical_bound_never_arms(self):
        source = self.app._research_desulf_budget_source
        def incomplete(**kwargs):
            result = self.prepare_original_budget(**kwargs)
            return replace(result, physical_off_upper_s=None)
        self.app._research_desulf_budget_source = replace(
            source, prepare=incomplete)
        host = await self.start_accepted()
        failed = await self.tick(101., output=False)
        self.assertIn("RESEARCH_STOP", failed["log_event"])
        self.assertEqual(self.edge_actions, [])
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"), 0)

    def test_deadline_budget_refuses_nonphysical_and_exhausted_values(self):
        self.assertEqual(reserve_edge_deadline_ms(
            max_wall_s=150., independently_proven_off_upper_s=12.),137000)
        self.assertIsNone(reserve_edge_deadline_ms(
            max_wall_s=12., independently_proven_off_upper_s=12.))
        self.assertIsNone(reserve_edge_deadline_ms(
            max_wall_s=150., independently_proven_off_upper_s=float("nan")))
        self.assertIsNone(reserve_edge_deadline_ms(
            max_wall_s=150., independently_proven_off_upper_s=0.))


if __name__ == "__main__":
    import unittest
    unittest.main()
