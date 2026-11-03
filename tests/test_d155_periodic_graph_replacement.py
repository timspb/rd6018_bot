import asyncio
import logging
import types
import unittest
from unittest.mock import AsyncMock, patch

import operator_hmi as hmi
from operator_dashboard import install_operator_graph_dashboard
from test_operator_graph_fallback import FakeApp


class D155PeriodicGraphReplacementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app=FakeApp(graph=True)
        self.app.charge_controller.is_active=False
        self.app.rd_control_mode_manager.hands_off=True
        self.app.logger=logging.getLogger("d155-test")
        self.app.user_dashboard={1:77}
        self.app.chat_dashboard={10:77}
        self.app.bot.send_photo=AsyncMock(return_value=types.SimpleNamespace(message_id=88))
        self.app.bot.edit_message_media=AsyncMock(side_effect=RuntimeError("message to edit not found"))
        self.old=(hmi.build_operator_hmi_state,hmi.render_operator_panel,hmi.render_operator_details,hmi._render_graph_workspace)
        install_operator_graph_dashboard(self.app)
        self.app.user_graph_dashboard[1]=77
        self.app.user_graph_chat[1]=10
        self.app.chat_graph_dashboard[10]=77

    async def asyncTearDown(self):
        (hmi.build_operator_hmi_state,hmi.render_operator_panel,hmi.render_operator_details,hmi._render_graph_workspace)=self.old

    async def test_permanent_message_error_publishes_replacement_and_rebinds_all_ids(self):
        with patch.object(hmi,"_graph_keyboard",return_value=types.SimpleNamespace(inline_keyboard=[])):
            await self.app._refresh_graph_message(10,1)
        self.app.bot.send_photo.assert_awaited_once()
        self.assertEqual(self.app.user_graph_dashboard[1],88)
        self.assertEqual(self.app.chat_graph_dashboard[10],88)
        self.assertEqual(self.app.user_dashboard[1],88)
        self.assertEqual(self.app.chat_dashboard[10],88)
        self.assertEqual(self.app._graph_cache_keys[1][1],2)

    async def test_transient_network_error_keeps_workspace_and_retries(self):
        self.app.bot.edit_message_media.side_effect=RuntimeError("connection reset")
        with patch.object(hmi,"_graph_keyboard",return_value=types.SimpleNamespace(inline_keyboard=[])):
            await self.app._refresh_graph_message(10,1)
        self.app.bot.send_photo.assert_not_awaited()
        self.assertEqual(self.app.user_graph_dashboard[1],77)
        self.assertNotIn(1,self.app._graph_cache_keys)

    async def test_failed_replacement_keeps_original_mapping(self):
        self.app.bot.send_photo.side_effect=RuntimeError("network timeout")
        with patch.object(hmi,"_graph_keyboard",return_value=types.SimpleNamespace(inline_keyboard=[])):
            await self.app._refresh_graph_message(10,1)
        self.assertEqual(self.app.user_graph_dashboard[1],77)
        self.assertNotIn(1,self.app._graph_cache_keys)

    async def test_not_modified_keeps_message_but_advances_cache(self):
        self.app.bot.edit_message_media.side_effect=RuntimeError("message is not modified")
        with patch.object(hmi,"_graph_keyboard",return_value=types.SimpleNamespace(inline_keyboard=[])):
            await self.app._refresh_graph_message(10,1)
        self.assertEqual(self.app.user_graph_dashboard[1],77)
        self.assertEqual(self.app._graph_cache_keys[1][1],2)
        self.app.bot.send_photo.assert_not_awaited()


if __name__=="__main__":
    unittest.main()
