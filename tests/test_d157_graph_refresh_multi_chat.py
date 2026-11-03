"""Integration-level transport tests without Telegram networking or charger actuation."""
import logging
import types
import unittest
from unittest.mock import AsyncMock, patch
import operator_hmi as hmi
from operator_dashboard import install_operator_graph_dashboard, _graph_refresh_targets
from test_operator_graph_fallback import FakeApp


class GraphRefreshMultiChatTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = FakeApp(graph=True)
        self.app.charge_controller.is_active = False
        self.app.rd_control_mode_manager.hands_off = True
        self.app.logger = logging.getLogger("d157")
        self.app.bot.edit_message_media = AsyncMock(return_value=True)
        self.app.bot.send_photo = AsyncMock(side_effect=RuntimeError("no user messages expected"))
        self.original = (hmi.build_operator_hmi_state, hmi.render_operator_panel,
                         hmi.render_operator_details, hmi._render_graph_workspace)
        install_operator_graph_dashboard(self.app)
        # Telegram message_id=77 in BOTH chats; IDs are chat-scoped.
        self.app.user_graph_dashboard.update({1: 77, 2: 77})
        self.app.user_graph_chat.update({1: 10, 2: 20})
        self.app.chat_graph_dashboard.update({10: 77, 20: 77})

    async def asyncTearDown(self):
        (hmi.build_operator_hmi_state, hmi.render_operator_panel,
         hmi.render_operator_details, hmi._render_graph_workspace) = self.original

    async def test_both_graphs_edit_only_their_own_chat(self):
        with patch.object(hmi, "_graph_keyboard",
                          return_value=types.SimpleNamespace(inline_keyboard=[])):
            for chat_id, user_id in _graph_refresh_targets(self.app):
                await self.app._refresh_graph_message(chat_id, user_id)
        calls = self.app.bot.edit_message_media.await_args_list
        self.assertEqual([(c.kwargs["chat_id"], c.kwargs["message_id"])
                          for c in calls], [(10, 77), (20, 77)])
        self.app.bot.send_photo.assert_not_awaited()

    async def test_wrong_chat_is_rejected_before_networking(self):
        with patch.object(hmi, "_graph_keyboard",
                          return_value=types.SimpleNamespace(inline_keyboard=[])):
            await self.app._refresh_graph_message(20, 1)
        self.app.bot.edit_message_media.assert_not_awaited()
        self.app.bot.send_photo.assert_not_awaited()

    async def test_replacement_of_first_chat_does_not_affect_second(self):
        self.app.bot.edit_message_media.side_effect = [
            RuntimeError("message to edit not found"), True
        ]
        self.app.bot.send_photo = AsyncMock(
            return_value=types.SimpleNamespace(message_id=88)
        )
        with patch.object(hmi, "_graph_keyboard",
                          return_value=types.SimpleNamespace(inline_keyboard=[])):
            for chat_id, user_id in list(_graph_refresh_targets(self.app)):
                await self.app._refresh_graph_message(chat_id, user_id)
        self.assertEqual(self.app.user_graph_dashboard, {1: 88, 2: 77})
        self.assertEqual(self.app.chat_graph_dashboard, {10: 88, 20: 77})
        self.assertEqual(self.app.user_graph_chat, {1: 10, 2: 20})
        self.app.bot.send_photo.assert_awaited_once()
        self.assertEqual(self.app.bot.send_photo.await_args.args[0], 10)


if __name__ == "__main__":
    unittest.main()
