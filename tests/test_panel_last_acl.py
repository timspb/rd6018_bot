"""B528 ACL: terminal panel middleware must not leak operator data."""
RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.enums import ChatType
from aiogram.types import Chat, Message, User
from telegram_panel import PanelLastMiddleware


class PanelLastAclTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def event(chat_id):
        return Message(
            message_id=101,
            date=__import__("datetime").datetime.now(
                __import__("datetime").timezone.utc),
            chat=Chat(id=chat_id, type=ChatType.PRIVATE),
            from_user=User(id=chat_id, is_bot=False, first_name="Test"),
            text="/help",
        )

    async def test_denied_chat_cannot_receive_panel_after_handler_returns(self):
        manager=SimpleNamespace(
            app=SimpleNamespace(_is_chat_allowed=lambda chat: chat==1),
            after_event=AsyncMock(),
        )
        middleware=PanelLastMiddleware(manager)
        handler=AsyncMock(return_value=None)
        await middleware(handler,self.event(998),{})
        handler.assert_awaited_once()
        manager.after_event.assert_not_awaited()

    async def test_authorized_chat_keeps_normal_panel_lifecycle(self):
        manager=SimpleNamespace(
            app=SimpleNamespace(_is_chat_allowed=lambda chat: chat==1),
            after_event=AsyncMock(),
        )
        middleware=PanelLastMiddleware(manager)
        await middleware(AsyncMock(return_value=None),self.event(1),{})
        manager.after_event.assert_awaited_once()

    async def test_missing_acl_cannot_publish_operator_panel(self):
        manager=SimpleNamespace(app=SimpleNamespace(),after_event=AsyncMock())
        await PanelLastMiddleware(manager)(
            AsyncMock(return_value=None),self.event(998),{})
        manager.after_event.assert_not_awaited()

    async def test_acl_failure_must_not_publish(self):
        def invalid_acl(chat):
            raise ValueError("invalid chat identifier")
        manager=SimpleNamespace(
            app=SimpleNamespace(_is_chat_allowed=invalid_acl),
            after_event=AsyncMock(),
        )
        await PanelLastMiddleware(manager)(
            AsyncMock(return_value=None),self.event(998),{})
        manager.after_event.assert_not_awaited()
