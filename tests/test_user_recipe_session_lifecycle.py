from application.execution_intent.models import SafetyContext
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

from application.recipe_session_lifecycle import (
    RecipeSession, RecipeExecutionIdentity, advance_recipe_session, restore_recipe_session,
    advance_durable_recipe_session, restore_durable_recipe_session,
    request_durable_recipe_stop,
)
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_runner import RunnerState


class FakePort:
    def __init__(self):
        self.calls = []

    async def read_live(self):
        return {"switch": "on"}

    async def apply_intent(self, intent, *, identity):
        self.calls.append(("set", intent))
        return SimpleNamespace(accepted=True, verified=True)

    async def disable(self, intent, *, identity, reason):
        self.calls.append(("off", intent))
        return SimpleNamespace(accepted=True, verified=True)


class InterruptedPort(FakePort):
    async def apply_intent(self, intent, *, identity):
        self.calls.append(("set", intent))
        raise RuntimeError("simulated process interruption after SET reservation")


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.recipe = parse_recipe({"id": "draft", "version": 1, "steps": [
            {"action": "set", "params": {"voltage_v": 14.7, "current_a": 1.0},
             "until": {"after_seconds": 10}},
            {"action": "off", "params": {}, "until": {"after_seconds": 3}},
        ]}, max_voltage_v=15.5, max_current_a=7.2)
        self.identity = RecipeExecutionIdentity("existing-session", "trace")

    async def test_no_unadmitted_execution_and_restore_stays_inactive(self):
        port = FakePort()
        session = RecipeSession(self.recipe, self.identity)
        with self.assertRaises(RuntimeError):
            await advance_recipe_session(session, port=port, now_s=100,
                                         measurements={}, safety_context=SafetyContext(), )
        self.assertEqual(port.calls, [])
        restored = restore_recipe_session(recipe=self.recipe, identity=self.identity,
                                          state=RunnerState())
        self.assertTrue(restored.restored_inactive)

    async def test_admitted_active_session_progresses_with_canonical_port(self):
        port = FakePort()
        session = RecipeSession(self.recipe, self.identity)
        session, receipt = await advance_recipe_session(
            session, port=port, now_s=100, measurements={},
            safety_context=SafetyContext(), persist_state=lambda state: None)
        self.assertTrue(receipt.verified)
        self.assertEqual(port.calls[0][0], "set")
        session, receipt = await advance_recipe_session(
            session, port=port, now_s=110, measurements={},
            safety_context=SafetyContext(), persist_state=lambda state: None)
        self.assertTrue(receipt.output_off)
        self.assertEqual(port.calls[1][0], "off")
        session, receipt = await advance_recipe_session(
            session, port=port, now_s=113, measurements={},
            safety_context=SafetyContext(), persist_state=lambda state: None)
        self.assertTrue(session.state.completed)
        self.assertTrue(receipt.output_off)

    async def test_preflight_blocks_wait_after_live_set(self):
        bad = parse_recipe({"id": "unsafe-order", "version": 1, "steps": [
            {"action": "set", "params": {"voltage_v": 14.7, "current_a": 1},
             "until": {"after_seconds": 2}},
            {"action": "wait", "params": {}, "until": {"after_seconds": 2}},
        ]}, max_voltage_v=15.5, max_current_a=7.2)
        port = FakePort()
        session = RecipeSession(bad, self.identity)
        with self.assertRaises(ValueError):
            await advance_recipe_session(session, port=port, now_s=100,
                                         measurements={}, safety_context=SafetyContext(), )
        self.assertEqual(port.calls, [])

    async def test_write_ahead_failure_prevents_hardware_command(self):
        port = FakePort()
        session = RecipeSession(self.recipe, self.identity)
        def fail_write(_state):
            raise OSError("disk full")
        with self.assertRaises(OSError):
            await advance_recipe_session(
                session, port=port, now_s=100, measurements={},
                 safety_context=SafetyContext(), persist_state=fail_write)
        self.assertEqual(port.calls, [])

    async def test_durable_stop_before_reservation_is_idempotent_and_blocks_restart(self):
        with tempfile.TemporaryDirectory() as td:
            state, journal = Path(td)/"runner.json", Path(td)/"journal.jsonl"
            session = RecipeSession(self.recipe, self.identity)
            self.assertTrue(await request_durable_recipe_stop(session, reason="operator stop",
                state_path=state, journal_path=journal))
            self.assertFalse(await request_durable_recipe_stop(session, reason="repeat",
                state_path=state, journal_path=journal))
            port=FakePort()
            with self.assertRaisesRegex(RuntimeError,"replay prohibited"):
                await advance_durable_recipe_session(session,port=port,now_s=100,
                    measurements={},safety_context=SafetyContext(),state_path=state,
                    journal_path=journal)
            self.assertEqual(port.calls, [])

    async def test_stop_during_pending_set_preserves_pending_and_never_replays(self):
        with tempfile.TemporaryDirectory() as td:
            state, journal = Path(td)/"runner.json", Path(td)/"journal.jsonl"
            session=RecipeSession(self.recipe,self.identity); port=InterruptedPort()
            with self.assertRaisesRegex(RuntimeError,"simulated process interruption"):
                await advance_durable_recipe_session(session,port=port,now_s=100,
                    measurements={},safety_context=SafetyContext(),state_path=state,
                    journal_path=journal)
            session=restore_durable_recipe_session(recipe=self.recipe,identity=self.identity,
                state_path=state)
            saved_before=state.read_bytes()
            self.assertIsNotNone(session.state.pending)
            self.assertTrue(await request_durable_recipe_stop(session,reason="operator stop",
                state_path=state,journal_path=journal))
            self.assertEqual(state.read_bytes(),saved_before)
            restored=restore_durable_recipe_session(recipe=self.recipe,identity=self.identity,
                state_path=state)
            self.assertTrue(restored.restored_inactive)
            self.assertIsNotNone(restored.state.pending)
            before=list(port.calls)
            with self.assertRaisesRegex(RuntimeError,"replay prohibited"):
                await advance_durable_recipe_session(restored,port=port,now_s=101,
                    measurements={},safety_context=SafetyContext(),state_path=state,
                    journal_path=journal)
            self.assertEqual(port.calls,before)


    async def test_reviewed_stop_retries_budget_halt_after_database_failure(self):
        from unittest.mock import AsyncMock, patch
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
        from application.recovery_budget_runner import ReviewedRecipeBudget
        identity = BudgetIdentity(self.identity.session_id, "battery", 1,
            f"step:{self.recipe.recipe_id}:{self.recipe.version}", self.recipe.digest)
        review = SessionServiceReview(1, identity.session_id, identity.battery_id,
            "recovery", identity.recipe_scope)
        budget = ReviewedRecipeBudget(identity, review, lambda _: None, None)
        session = RecipeSession(self.recipe, self.identity,
            RunnerState(budget_identity=identity))
        with tempfile.TemporaryDirectory() as td:
            state, journal = Path(td)/"runner.json", Path(td)/"journal.jsonl"
            ledger = SimpleNamespace(halt=None, retirement=None)
            with patch("application.recovery_budget_store.read_budget",
                       new_callable=AsyncMock, return_value=(0, ledger)) as read, patch(
                 "application.recovery_budget_store.halt_budget",
                 new_callable=AsyncMock,
                 side_effect=[OSError("synthetic db failure"), (1, ledger)]) as halt:
                self.assertTrue(await request_durable_recipe_stop(
                    session, reason="operator", state_path=state, journal_path=journal,
                    reviewed_budget=budget))
                self.assertFalse(await request_durable_recipe_stop(
                    session, reason="retry", state_path=state, journal_path=journal,
                    reviewed_budget=budget))
                self.assertEqual(read.await_count, 2)
                self.assertEqual(halt.await_count, 2)
            port = FakePort()
            with self.assertRaisesRegex(RuntimeError, "replay prohibited"):
                await advance_durable_recipe_session(RecipeSession(self.recipe, self.identity),
                    port=port, now_s=100, measurements={},
                    safety_context=SafetyContext(), state_path=state,
                    journal_path=journal)
            self.assertEqual(port.calls, [])

    async def test_reviewed_set_without_stop_journal_cannot_call_port(self):
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
        from application.recovery_budget_runner import ReviewedRecipeBudget
        identity = BudgetIdentity(self.identity.session_id, "battery", 1,
            f"step:{self.recipe.recipe_id}:{self.recipe.version}", self.recipe.digest)
        review = SessionServiceReview(1, identity.session_id, identity.battery_id,
            "recovery", identity.recipe_scope)
        budget = ReviewedRecipeBudget(identity, review, lambda _: None, None)
        with tempfile.TemporaryDirectory() as td:
            port = FakePort()
            with self.assertRaisesRegex(RuntimeError, "durable STOP journal"):
                await advance_durable_recipe_session(RecipeSession(self.recipe, self.identity),
                    port=port, now_s=100, measurements={},
                    safety_context=SafetyContext(), state_path=Path(td)/"runner.json",
                    reviewed_budget=budget)
            self.assertEqual(port.calls, [])
