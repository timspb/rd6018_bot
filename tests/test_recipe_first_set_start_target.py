import tempfile
import types
from pathlib import Path
import unittest
from unittest.mock import patch

from pb_domain import BatteryCondition, ChargeIntent
from runtime.safety.output_policy import EnableResult
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_library import RecipeLibrary
from application.start_transaction_service import start_profile_transactional
from test_start_transaction_service import FakeApp, FakeMessage


class FirstSetAtStartTests(unittest.IsolatedAsyncioTestCase):
    def _install_synthetic_review(self):
        from unittest.mock import AsyncMock
        from application.start_service_review import StartServiceReview
        from runtime.charge.evidence.service_assessment import RecoveryReview
        # Admission itself is exercised against an isolated real DB in D08 tests.
        reviewer = patch("application.start_transaction_service.review_automatic_start",
                         new=AsyncMock(return_value=StartServiceReview(RecoveryReview.CANDIDATE_REVIEWED)))
        reviewer.start()
        self.addCleanup(reviewer.stop)

    async def asyncSetUp(self):
        self._install_synthetic_review()

    async def _exercise(self, *, voltage, current, ceiling_v=18.0, ceiling_i=20.0,
                        receipt_enabled=True, intent=ChargeIntent.RECOVERY, later_voltage=None):
        with tempfile.TemporaryDirectory() as root:
            catalog = RecipeCatalog(RecipeLibrary(root, max_voltage_v=ceiling_v, max_current_a=ceiling_i))
            steps = [{"action": "set", "params": {"voltage_v": voltage, "current_a": current},
                      "until": {"after_seconds": 30}}]
            if later_voltage is not None:
                steps.append({"action": "set", "params": {"voltage_v": later_voltage, "current_a": current},
                              "until": {"after_seconds": 30}})
            steps.append({"action": "off", "params": {}, "until": {"after_seconds": 1}})
            catalog.library.save({"id": "chosen", "version": 1, "steps": steps})
            app = FakeApp(EnableResult(enabled=True))
            app.execution_port.receipt_enabled = receipt_enabled
            port_patch = patch(
                "application.start_transaction_service.get_or_create_execution_port",
                side_effect=lambda current_app: current_app.execution_port,
            )
            port_patch.start()
            self.addCleanup(port_patch.stop)
            app.session_path = Path(root) / "charge_session.json"
            app._user_recipe_catalog = catalog
            message = FakeMessage()
            pending = types.SimpleNamespace(
                profile="EFB", capacity_ah=70., intent=intent,
                battery_id="efb-70", condition=BatteryCondition.UNKNOWN,
                recipe_id="chosen", recipe_version=1,
            )
            with patch("runtime.charge.persistence.SESSION_FILE", str(app.session_path)):
                result = await start_profile_transactional(app, message, pending)
            app.session_bytes = app.session_path.read_bytes() if app.session_path.exists() else None
            if result:
                from runtime.charge.programs.recipe_runner_store import load_runner
                binding = app.charge_controller._existing_recipe_execution_binding
                app.test_initial_runner_state = load_runner(binding.state_path, binding.session.recipe)
            return app, message, result

    async def test_initial_set_is_used_by_physical_enable_not_profile(self):
        app, msg, result = await self._exercise(voltage=13.8, current=1.2)
        self.assertTrue(result, msg.answers)
        self.assertAlmostEqual(app.hass.enable_kwargs["voltage_v"], 13.8)
        self.assertAlmostEqual(app.hass.enable_kwargs["current_a"], 1.2)
        # The initial recipe SET is carried through the verified V/I start.
        binding = app.charge_controller._existing_recipe_execution_binding
        self.assertEqual(binding.session.recipe.recipe_id, "chosen")
        self.assertEqual(binding.session.recipe.steps[0]["params"]["voltage_v"], 13.8)
        self.assertIsNotNone(binding.session.state.step)
        self.assertEqual(binding.session.state.step.step_index, 0)
        self.assertIsNone(binding.session.state.pending)
        self.assertEqual(app.test_initial_runner_state, binding.session.state)
        import json
        from runtime.charge.programs.step_session_identity import read_step_session
        document=json.loads(app.session_bytes)
        selection=read_step_session(document)
        self.assertEqual(selection.digest,binding.session.recipe.digest)
        self.assertEqual(selection.session_id,binding.session.identity.session_id)
        self.assertEqual(selection,app.charge_controller._step_recipe_session_identity)
        from runtime.charge.programs.recipe_runner import tick
        first_tick = tick(binding.session.recipe, binding.session.state,
                          now_s=binding.session.state.step.entered_at_s + 1,
                          measurements={"voltage": 13.8, "current": 0.1})
        self.assertIsNone(first_tick.command, "first tick must not replay verified SET")
        self.assertIn("USER_RECIPE_FIRST_SET=13.800V,1.200A", app.events[-1][-1])
        self.assertIn("Первый SET рецепта: 13.80 В / 1.20 А", msg.answers[-1][0])

    async def test_runner_persistence_failure_contained_by_verified_off(self):
        from unittest.mock import patch
        with patch(
            "runtime.charge.programs.recipe_runner_store.save_runner",
            side_effect=OSError("test write failed"),
        ):
            app, msg, result = await self._exercise(voltage=13.8, current=1.2)
        self.assertFalse(result)
        self.assertTrue(app.charge_controller.stopped)
        self.assertEqual(app.execution_port.off_calls, 1)
        self.assertFalse(app.execution_port.session_recovery_guard.quarantined)
        self.assertIsNone(getattr(app.charge_controller,
                                  "_existing_recipe_execution_binding", None))
        self.assertIsNone(app.session_bytes)
        self.assertIn("ошибка транзакции", msg.answers[-1][0])

    async def test_runner_persistence_failure_unverified_off_reports_risk(self):
        from unittest.mock import patch
        with patch(
            "runtime.charge.programs.recipe_runner_store.save_runner",
            side_effect=OSError("test write failed"),
        ):
            app, msg, result = await self._exercise(
                voltage=13.8, current=1.2, receipt_enabled=False,
            )
        self.assertFalse(result)
        self.assertFalse(app.charge_controller.stopped)
        self.assertTrue(app.charge_controller.is_active)
        self.assertEqual(app.execution_port.off_calls, 1)
        self.assertTrue(app.execution_port.session_recovery_guard.quarantined)
        self.assertIsNone(getattr(app.charge_controller,
                                  "_existing_recipe_execution_binding", None))
        self.assertIsNotNone(app.session_bytes)
        self.assertIn(b"start_transaction_pending_v1", app.session_bytes)
        self.assertIn("ошибка транзакции", msg.answers[-1][0])

    async def test_voltage_exceeds_active_battery_envelope_no_enable(self):
        app, msg, result = await self._exercise(voltage=17.0, current=1.2)
        self.assertFalse(result)
        self.assertFalse(app.charge_controller.is_active)
        self.assertIsNone(app.hass.enable_kwargs)
        self.assertIn("ceiling", msg.answers[-1][0])

    async def test_current_cannot_be_silently_capped_at_first_set(self):
        app, msg, result = await self._exercise(voltage=13.8, current=13.0)
        self.assertFalse(result)
        self.assertFalse(app.charge_controller.is_active)
        self.assertIsNone(app.hass.enable_kwargs)
        self.assertIn("current limit", msg.answers[-1][0])



    async def test_normal_rejects_recovery_voltage_at_any_step_before_output(self):
        for first, later in ((16.5, None), (14.7, 16.5)):
            with self.subTest(first=first, later=later):
                app, msg, result = await self._exercise(voltage=first, current=1.2,
                                                         intent=ChargeIntent.NORMAL, later_voltage=later)
                self.assertFalse(result)
                self.assertFalse(app.charge_controller.is_active)
                self.assertIsNone(app.hass.enable_kwargs)
                self.assertIsNone(app.session_bytes)
                self.assertIn("ceiling", msg.answers[-1][0])

    async def test_normal_bounded_step_still_starts(self):
        app, msg, result = await self._exercise(voltage=14.7, current=1.2,
                                                 intent=ChargeIntent.NORMAL)
        self.assertTrue(result,msg.answers)
        self.assertAlmostEqual(app.hass.enable_kwargs["recipe_voltage_ceiling_v"],15.4)
