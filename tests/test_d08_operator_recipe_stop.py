"""D08: existing physical operator STOP is independent of recipe journal/SQLite.

Tests are synthetic: no hardware, no second OFF owner, no claim of physical
latency or numeric-domain START admission.
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from application.execution_intent.models import SafetyContext
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import RecipeSession, advance_durable_recipe_session
from operator_managed_stop import _stop_exact_session
from runtime.charge.programs.recipe_journal import read_events
from runtime.charge.programs.recipe_schema import parse_recipe


class OperatorRecipeStopTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.recipe = parse_recipe(
            {"id":"stop-test", "version":1, "steps":[
                {"action":"set", "params":{"voltage_v":14.4,"current_a":1},
                 "until":{"after_seconds":10}},
                {"action":"off","params":{},"until":{"after_seconds":1}},
            ]}, max_voltage_v=15.5, max_current_a=7.2)
        self.session = RecipeSession(self.recipe, RecipeExecutionIdentity("s123", "trace"))
        self.binding = ExistingRecipeBinding(
            session=self.session, port=None, safety_context=SafetyContext(),
            voltage_ceiling_v=15.5, state_path=self.root/"runner.json",
            journal_path=self.root/"events.jsonl")
        self.events = []
        self.controller = SimpleNamespace(
            is_active=True, recovery_trace_context={"session_id":"s123"},
            total_start_time=101.,
            _step_recipe_session_identity=SimpleNamespace(session_id="s123"),
            _existing_recipe_execution_binding=self.binding)
        async def hard_stop():
            self.events.append("HARD_STOP")
            self.controller.is_active = False
            self.controller._existing_recipe_execution_binding = None
        self.app = SimpleNamespace(
            charge_controller=self.controller,
            manual_session_manager=SimpleNamespace(is_active=False),
            _hard_stop_charge=hard_stop, _clear_manual_off=lambda:self.events.append("CLEAR"))

    async def stop(self, token="auto:s123"):
        with patch("operator_managed_stop.log_verified_auto_stop"):
            return await _stop_exact_session(self.app, token)

    async def test_exact_auto_stop_off_precedes_durable_stop_and_blocks_restart(self):
        from unittest.mock import AsyncMock
        from application import recipe_operator_stop_observer
        original = recipe_operator_stop_observer.request_durable_recipe_stop

        async def capture(*args, **kwargs):
            self.events.append("JOURNAL")
            return await original(*args, **kwargs)

        with patch("application.recipe_operator_stop_observer.request_durable_recipe_stop",
                   side_effect=capture):
            ok, _ = await self.stop()
        self.assertTrue(ok)
        self.assertEqual(self.events, ["HARD_STOP", "JOURNAL", "CLEAR"])
        self.assertEqual(len(read_events(self.root/"events.jsonl")), 1)
        self.assertEqual(read_events(self.root/"events.jsonl")[0]["event"],"STOP_REQUESTED")
        # No later SET, even when someone erroneously tries the old in-memory
        # recipe session with a port after OFF.
        port = SimpleNamespace(read_live=AsyncMock(return_value={"switch":"off"}),
                               enable=AsyncMock(), apply_intent=AsyncMock())
        with self.assertRaisesRegex(RuntimeError, "replay prohibited"):
            await advance_durable_recipe_session(
                self.session, port=port, now_s=1, measurements={},
                safety_context=SafetyContext(), state_path=self.binding.state_path,
                journal_path=self.binding.journal_path)
        port.enable.assert_not_awaited()
        port.apply_intent.assert_not_awaited()

    async def test_sqlite_or_journal_failure_cannot_prevent_physical_stop(self):
        with patch("application.recipe_operator_stop_observer.request_durable_recipe_stop",
                   side_effect=OSError("synthetic disk fault")) as journal:
            ok, _ = await self.stop()
        self.assertTrue(ok)
        self.assertEqual(self.events, ["HARD_STOP", "CLEAR"])
        journal.assert_called_once()

    async def test_stale_exact_token_cannot_stop_or_write_journal(self):
        ok, _ = await self.stop("auto:other")
        self.assertFalse(ok)
        self.assertEqual(self.events, [])
        self.assertFalse((self.root/"events.jsonl").exists())

    async def test_mismatched_recipe_identity_still_hard_stops_but_no_journal(self):
        self.controller._step_recipe_session_identity = SimpleNamespace(session_id="foreign")
        ok, _ = await self.stop()
        self.assertTrue(ok)
        self.assertEqual(self.events, ["HARD_STOP", "CLEAR"])
        self.assertFalse((self.root/"events.jsonl").exists())

    async def test_off_failure_is_not_declared_as_stop_success(self):
        from runtime.safety.runtime_guard import OutputOffNotConfirmed
        async def fail_off():
            self.events.append("HARD_STOP")
            raise RuntimeError("physical OFF failed unrelated error")
        self.app._hard_stop_charge = fail_off
        ok, _ = await self.stop()
        self.assertFalse(ok)
        self.assertEqual(self.events, ["HARD_STOP"])
        self.assertFalse((self.root/"events.jsonl").exists())
