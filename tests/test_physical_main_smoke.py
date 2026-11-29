RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from physical_test_control_main_smoke import MainSmokeExtension, MAX_CURRENT_A


class MainSmokeTests(unittest.IsolatedAsyncioTestCase):
    def make_fixture(self, current=0.8, accepted=True):
        state = {"on": False}
        lease = SimpleNamespace(armed=False, tripped=False, boot_quarantine=False, generation=4)
        async def live():
            return {"switch": "on" if state["on"] else "off",
                    "output_state_code_v2": 1 if state["on"] else 0,
                    "protection_code": 0, "voltage": 13.0, "current": 0.7,
                    "battery_voltage": 12.69, "temp_ext": 27.0}
        async def start(_intent):
            if accepted:
                state["on"] = True
                lease.armed = True
            return SimpleNamespace(accepted=accepted, reason="denied" if not accepted else "started")
        async def off():
            state["on"] = False
            lease.armed = False
            return True
        control = SimpleNamespace(
            dispatch=AsyncMock(return_value={"ok": False}),
            _raw_live=live, _lease_state=AsyncMock(side_effect=lambda: lease),
            _is_on=lambda v: v["switch"] == "on" and v["output_state_code_v2"] == 1,
            _is_off=lambda v: v["switch"] == "off" and v["output_state_code_v2"] == 0,
            _require_fields=lambda req, fields: None,
            _operation_lock=asyncio.Lock(),
            _error=lambda message: {"ok": False, "error": message},
        )
        preview = SimpleNamespace(current_a=current, voltage_v=14.4, stage="MAIN")
        preflight = SimpleNamespace(evaluate=AsyncMock(return_value=SimpleNamespace(
            allowed=True, reasons=(), target_preview=preview)))
        route = SimpleNamespace(preflight=preflight, _request_from_intent=lambda i: i, submit=AsyncMock(side_effect=start))
        controller = SimpleNamespace(is_active=False, stop=Mock())
        app = SimpleNamespace(_v3_production_start_route=route, charge_controller=controller)
        port = SimpleNamespace(request_verified_off=AsyncMock(side_effect=off))
        extension = MainSmokeExtension(app,control)
        extension._native_target = Mock(return_value=(14.36, current))
        extension._arm_watchdog = AsyncMock(return_value=object())
        extension._finish_watchdog = AsyncMock(return_value=None)
        return extension,route,port,controller

    async def test_rejects_unbounded_main_without_start(self):
        ext, route, port, controller = self.make_fixture(current=7.2)
        from physical_test_control import PhysicalTestControlError
        ext._native_target = Mock(side_effect=PhysicalTestControlError("pinned native MAIN target exceeds smoke envelope"))
        with patch("physical_test_control_main_smoke.get_or_create_execution_port", return_value=port):
            result = await ext.dispatch({"op":"main_smoke_1a"})
        self.assertFalse(result["ok"])
        self.assertIn("exceeds",result["error"])
        route.submit.assert_not_awaited()

    async def test_bounded_cycle_uses_route_and_verified_stop(self):
        ext, route, port, controller = self.make_fixture()
        with patch("physical_test_control_main_smoke.get_or_create_execution_port", return_value=port):
            with patch("physical_test_control_main_smoke.HOLD_S", 0.01):
                result = await ext.dispatch({"op":"main_smoke_1a"})
        self.assertTrue(result["ok"],result)
        route.submit.assert_awaited_once()
        port.request_verified_off.assert_awaited_once()

    async def test_denied_start_still_verifies_off(self):
        ext, route, port, controller = self.make_fixture(accepted=False)
        with patch("physical_test_control_main_smoke.get_or_create_execution_port", return_value=port):
            result = await ext.dispatch({"op":"main_smoke_1a"})
        self.assertFalse(result["ok"])
        port.request_verified_off.assert_awaited_once()

    async def test_real_native_recipe_projects_one_ampere(self):
        from pathlib import Path
        import tempfile
        from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
        from physical_test_control_main_smoke import RECIPE_NAME
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            library = NativeRecipeDraftLibrary(directory / "native_recipe_drafts")
            library.save(RECIPE_NAME, 1, {
                "schema": 1, "base_recipe_id": "native_ca_ca_normal",
                "execution_kind": "native_authority",
                "overrides": {
                    "charge.main.ca_voltage_v": 14.4,
                    "charge.main.current_c_rate": 1.0/72.0,
                },
            })
            ext, route, port, controller = self.make_fixture()
            ext.app._user_recipe_catalog = SimpleNamespace(
                library=SimpleNamespace(root=directory / "user_recipes"))
            voltage, current = MainSmokeExtension._native_target(ext, 27.0)
            self.assertAlmostEqual(voltage, 14.36, places=2)
            self.assertAlmostEqual(current, 1.0)

    async def test_missing_recipe_rejected_without_start(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            ext, route, port, controller = self.make_fixture()
            ext._native_target = MainSmokeExtension._native_target.__get__(ext)
            ext.app._user_recipe_catalog = SimpleNamespace(
                library=SimpleNamespace(root=Path(root) / "user_recipes"))
            with patch("physical_test_control_main_smoke.get_or_create_execution_port", return_value=port):
                result = await ext.dispatch({"op":"main_smoke_1a"})
            self.assertFalse(result["ok"])
            route.submit.assert_not_awaited()

if __name__ == "__main__":
    unittest.main()
