"""D167 integration: explicit active-Mix navigation appends a new Telegram workspace.

Fake Telegram bot; no real network or physical controller calls.
"""
import asyncio
import io
import logging
import types
import unittest
from unittest.mock import AsyncMock, patch
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import operator_hmi as hmi
from operator_dashboard import install_operator_graph_dashboard
from test_operator_graph_fallback import FakeApp

class D167FreshOperatorWorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app=FakeApp(graph=True)
        self.app.charge_controller.is_active=False
        self.app.rd_control_mode_manager.hands_off=True
        self.app.logger=logging.getLogger("d167")
        self.app.InlineKeyboardMarkup=InlineKeyboardMarkup
        self.app.operator_interface=types.SimpleNamespace(
            get_operator_snapshot=AsyncMock(return_value=object()),
            get_operator_actions=AsyncMock(return_value=None),
        )
        self.app.bot.send_photo=AsyncMock(return_value=types.SimpleNamespace(message_id=99))
        self.app.bot.send_message=AsyncMock(return_value=types.SimpleNamespace(message_id=99))
        self.app.bot.edit_message_media=AsyncMock()
        self.app.user_dashboard={7:23}
        self.app.chat_dashboard={22:23}
        self.old=(hmi.build_operator_hmi_state,hmi.render_operator_panel,
                  hmi.render_operator_details,hmi._render_graph_workspace)
        install_operator_graph_dashboard(self.app)
        self.app.user_graph_dashboard[7]=23
        self.app.user_graph_chat[7]=22
        self.app.chat_graph_dashboard[22]=23
        self.app._graph_cache_keys[7]=("2h",1,2)
        self.keyboard=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Mix",callback_data="operator_graph")
        ]])
        self.patchers=[
            patch("operator_dashboard.OperatorSnapshotProvider.hmi_state_from_snapshot",
                  return_value=types.SimpleNamespace()),
            patch("operator_dashboard.render_truthful_panel",return_value="Mix наблюдается"),
            patch("operator_dashboard._main_graph_markup",return_value=self.keyboard),
            patch("operator_dashboard._active_graph_panel_markup",return_value=self.keyboard),
        ]
        for p in self.patchers:p.start()

    async def asyncTearDown(self):
        for p in reversed(self.patchers):p.stop()
        task=getattr(self.app,"_graph_refresh_task",None)
        if task is not None:task.cancel()
        (hmi.build_operator_hmi_state,hmi.render_operator_panel,
         hmi.render_operator_details,hmi._render_graph_workspace)=self.old

    async def test_fresh_photo_appended_then_old_removed(self):
        result=await self.app._build_and_send_dashboard(22,7,
                    old_msg_id=None,anchor_msg_id=None,fresh_message=True)
        self.assertEqual(result,99)
        self.app.bot.send_photo.assert_awaited_once()
        self.assertEqual(self.app.bot.send_photo.await_args.args[0],22)
        self.assertEqual(self.app.user_graph_dashboard[7],99)
        self.assertEqual(self.app.chat_graph_dashboard[22],99)
        self.assertEqual(self.app.user_dashboard[7],99)
        self.assertEqual(self.app.chat_dashboard[22],99)
        self.assertEqual(self.app.bot.deleted,[(22,23)])
        self.app.bot.edit_message_media.assert_not_awaited()

    async def test_graph_send_failure_falls_back_to_visible_text(self):
        self.app.bot.send_photo.side_effect=RuntimeError("graph send rejected")
        result=await self.app._build_and_send_dashboard(22,7,
                     fresh_message=True)
        self.assertEqual(result,99)
        self.app.bot.send_message.assert_awaited_once()
        self.assertEqual(self.app.user_dashboard[7],99)
        self.assertNotIn(7,self.app.user_graph_dashboard)
        self.assertNotIn(22,self.app.chat_graph_dashboard)
        self.assertEqual(self.app.bot.deleted,[(22,23)])

    async def test_no_new_message_leaves_old_workspace_intact(self):
        self.app.bot.send_photo.side_effect=RuntimeError("timeout")
        self.app.bot.send_message.side_effect=RuntimeError("timeout")
        with self.assertRaises(RuntimeError):
            await self.app._build_and_send_dashboard(22,7,fresh_message=True)
        self.assertEqual(self.app.user_graph_dashboard[7],23)
        self.assertEqual(self.app.user_dashboard[7],23)
        self.assertEqual(self.app.bot.deleted,[])

if __name__=="__main__":
    unittest.main()
