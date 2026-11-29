RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from pb_domain import BatteryCondition, ChargeIntent
from runtime.safety.output_policy import EnableResult
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_library import RecipeLibrary
from application.start_transaction_service import start_profile_transactional
from charge_controller import ManagedChargeController
from tests.test_start_transaction_service import FakeApp, FakeController, FakeMessage


class MainSmokeProductionTransactionTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_main_target_is_one_amp_in_existing_start_owner(self):
        with tempfile.TemporaryDirectory(prefix="rd-main-smoke-fake-") as root:
            session_patch = patch(
                "runtime.charge.persistence.SESSION_FILE",
                str(Path(root) / "charge_session.json"),
            )
            port_patch = patch(
                "application.start_transaction_service.get_or_create_execution_port",
                side_effect=lambda app: app.execution_port,
            )
            with session_patch, port_patch:
                app = FakeApp(EnableResult(enabled=True))
                app._user_recipe_catalog = RecipeCatalog(RecipeLibrary(
                    Path(root)/"user_recipes", max_voltage_v=15.5, max_current_a=7.2,
                ))
                native = NativeRecipeDraftLibrary(Path(root)/"native_recipe_drafts")
                native.save("leoch72_main_1a_smoke", 1, {
                    "schema":1, "execution_kind":"native_authority",
                    "base_recipe_id":"native_ca_ca_normal",
                    "overrides":{
                        "charge.main.ca_voltage_v":14.4,
                        "charge.main.current_c_rate":1.0/72.0,
                    },
                })
                pending = types.SimpleNamespace(
                    profile="Ca/Ca", capacity_ah=72.0,
                    intent=ChargeIntent.NORMAL, condition=BatteryCondition.UNKNOWN,
                    battery_id="Leoch_72Ah",
                    native_recipe_name="leoch72_main_1a_smoke",
                    native_recipe_version=1,
                )
                # The fake fixture overrides MAIN with fixed 7A; use the real
                # production MAIN target so this tests actual native application.
                with patch.object(FakeController, "_main_target",
                                  ManagedChargeController._main_target):
                    ok = await start_profile_transactional(app, FakeMessage(), pending)
                self.assertTrue(ok)
                self.assertIsNotNone(app.hass.enable_kwargs)
                self.assertAlmostEqual(app.hass.enable_kwargs["voltage_v"],14.4,places=2)
                self.assertAlmostEqual(app.hass.enable_kwargs["current_a"],1.0,places=3)


if __name__ == "__main__":
    unittest.main()
