"""D165: actual UI contracts when external HANDS_OFF Mix is being observed.

No Telegram provider calls, no charger output commands.
"""
import ast
import logging
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from rd_live_adoption import publish_live_mix_takeover_panel
from runtime.ui.telegram.home import install_home_command

ROOT = Path(__file__).resolve().parents[1]


def actual_home_menu_decision(app):
    tree = ast.parse((ROOT / "bot.py").read_text(encoding="utf-8"))
    matches = [
        kw.value for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "install_home_command"
        for kw in node.keywords if kw.arg == "show_charge_menu"
    ]
    assert len(matches) == 1 and isinstance(matches[0], ast.Lambda)
    expression = ast.Expression(body=matches[0])
    return eval(compile(ast.fix_missing_locations(expression), "<home-route>", "eval"), {"app": app})()


def app_for(state="", controller=False, manual=False, managed=False):
    return types.SimpleNamespace(
        charge_controller=types.SimpleNamespace(is_active=controller),
        manual_session_manager=types.SimpleNamespace(is_active=manual),
        rd_live_mix_observer=types.SimpleNamespace(state=types.SimpleNamespace(value=state)),
        rd_managed_mix_adoption=types.SimpleNamespace(managed_authority=managed),
    )


class D165HomeOwnershipTests(unittest.TestCase):
    def test_active_live_delta_mix_restores_panel(self):
        self.assertFalse(actual_home_menu_decision(app_for("active")))
    def test_off_pending_live_mix_restores_panel(self):
        self.assertFalse(actual_home_menu_decision(app_for("off_pending")))
    def test_interrupted_live_mix_routes_to_status_not_fresh_start(self):
        self.assertFalse(actual_home_menu_decision(app_for("interrupted")))
    def test_normal_auto_or_manual_or_managed_mix_also_occupy_workspace(self):
        for app in (app_for(controller=True), app_for(manual=True), app_for(managed=True)):
            self.assertFalse(actual_home_menu_decision(app))
    def test_idle_allows_program_menu(self):
        self.assertTrue(actual_home_menu_decision(app_for()))


class D165PanelPublishTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_live_adoption_publishes_operator_panel(self):
        render = AsyncMock(return_value=209)
        app = types.SimpleNamespace(_build_and_send_dashboard=render,
                                    logger=logging.getLogger("d165"))
        call = types.SimpleNamespace(
            from_user=types.SimpleNamespace(id=15),
            message=types.SimpleNamespace(chat=types.SimpleNamespace(id=33)),
        )
        self.assertTrue(await publish_live_mix_takeover_panel(app, call))
        render.assert_awaited_once_with(chat_id=33, user_id=15,
                                        old_msg_id=None, anchor_msg_id=None,
                                        fresh_message=True)

    async def test_telegram_failure_does_not_unwind_successful_adoption(self):
        render = AsyncMock(side_effect=RuntimeError("Telegram timeout"))
        log = types.SimpleNamespace(error=lambda *a: None)
        app = types.SimpleNamespace(_build_and_send_dashboard=render, logger=log)
        call = types.SimpleNamespace(from_user=types.SimpleNamespace(id=15),
                                     message=types.SimpleNamespace(chat=types.SimpleNamespace(id=33)))
        self.assertFalse(await publish_live_mix_takeover_panel(app, call))
        render.assert_awaited_once()

    async def test_missing_panel_publisher_does_not_change_any_authority(self):
        app = types.SimpleNamespace(logger=logging.getLogger("d165"))
        call = types.SimpleNamespace(from_user=None,
                                     message=types.SimpleNamespace(chat=types.SimpleNamespace(id=33)))
        self.assertFalse(await publish_live_mix_takeover_panel(app, call))
        self.assertFalse(hasattr(app, "rd_live_mix_observer"))


if __name__ == "__main__":
    unittest.main()
