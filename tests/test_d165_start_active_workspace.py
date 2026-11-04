"""D165 route /start back to running MIX workspace without replacing it."""
import types
import unittest
from unittest.mock import AsyncMock
from runtime.ui.telegram.home import install_home_command

class Router:
    def __init__(self): self.handlers=[]
    def message(self, *args, **kwargs):
        def register(handler):
            self.handlers.append(handler)
            return handler
        return register

def fake():
    app=types.SimpleNamespace()
    app.router=Router()
    app._check_chat_and_respond=AsyncMock(return_value=True)
    app.bot=types.SimpleNamespace(delete_message=AsyncMock(return_value=True))
    app.user_dashboard={7:87}
    app.chat_dashboard={22:87}
    app._v3_modes_command_handler=AsyncMock()
    app.last_chat_id=None
    app.last_user_id=None
    msg=types.SimpleNamespace(
       from_user=types.SimpleNamespace(id=7),
       chat=types.SimpleNamespace(id=22))
    return app,msg

class D165StartHomeTests(unittest.IsolatedAsyncioTestCase):
    async def test_active_mix_keeps_tracked_graph_message(self):
        app,msg=fake()
        render=AsyncMock(return_value=87)
        install_home_command(app,render_home=render,show_charge_menu=lambda:False)
        await app.router.handlers[0](msg)
        render.assert_awaited_once_with(chat_id=22,user_id=7,
                old_msg_id=None,anchor_msg_id=None,fresh_message=True)
        app.bot.delete_message.assert_not_awaited()
        app._v3_modes_command_handler.assert_not_awaited()
        self.assertEqual(app.user_dashboard[7],87)

    async def test_idle_proceeds_to_program_menu(self):
        app,msg=fake()
        render=AsyncMock(return_value=88)
        install_home_command(app,render_home=render,show_charge_menu=lambda:True)
        await app.router.handlers[0](msg)
        app._v3_modes_command_handler.assert_awaited_once_with(msg)
        render.assert_not_awaited()
        app.bot.delete_message.assert_not_awaited()

    async def test_legacy_default_behavior_stays_available(self):
        app,msg=fake()
        render=AsyncMock(return_value=88)
        install_home_command(app,render_home=render)
        await app.router.handlers[0](msg)
        app.bot.delete_message.assert_awaited_once_with(22,87)
        render.assert_awaited_once_with(chat_id=22,user_id=7,
                                         old_msg_id=None,anchor_msg_id=None)
