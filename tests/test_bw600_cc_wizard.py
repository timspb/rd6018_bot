import asyncio
"""Opt-in custom CC form: same Telegram text ingress, no actuator."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from runtime.discharge.cc_profiles import Scope
from runtime.ui.telegram.discharge_cc_wizard import CustomCCWizard


class FakeMessage:
    def __init__(self, text: str, user_id: int = 11):
        self.text = text
        self.from_user = SimpleNamespace(id=user_id)
        self.replies = []

    async def answer(self, text: str, **kwargs):
        self.replies.append((text, kwargs))


def record(battery_id="leoch72"):
    return SimpleNamespace(
        identity=SimpleNamespace(
            battery_id=battery_id, nominal_capacity_ah=72,
        ),
    )


def test_custom_cc_form_for_battery_and_cell():
    async def _case():
        for scope, voltage in [(Scope.PACK, "10,5"), (Scope.CELL, "1,75")]:
            wizard = CustomCCWizard()
            intro = wizard.begin(11, "leoch72", scope, now=100)
            assert "пять" in intro.lower()
            msg = FakeMessage(f"3,6 {voltage} 90 8 100")
            with patch(
                "runtime.ui.telegram.discharge_cc_wizard.selected_battery_for_user",
                return_value=record(),
            ):
                assert await wizard.consume(msg, now=101) is True
            assert "START недоступен" in msg.replies[-1][0]
            assert "3.6" in msg.replies[-1][0]
            assert await wizard.consume(FakeMessage("not ours"), now=102) is False
    asyncio.run(_case())

def test_invalid_input_retries_and_cancel():
    async def _case():
        wizard = CustomCCWizard()
        wizard.begin(11, "leoch72", Scope.CELL, now=100)
        with patch(
            "runtime.ui.telegram.discharge_cc_wizard.selected_battery_for_user",
            return_value=record(),
        ):
            bad = FakeMessage("invalid data")
            assert await wizard.consume(bad, now=101)
            assert "Неверные" in bad.replies[-1][0]
            cancelled = FakeMessage("отмена")
            assert await wizard.consume(cancelled, now=102)
            assert not await wizard.consume(FakeMessage("hello"), now=103)
    asyncio.run(_case())

def test_cell_form_bound_to_exact_battery_and_timeout():
    async def _case():
        wizard = CustomCCWizard()
        wizard.begin(11, "leoch72", Scope.CELL, now=100)
        with patch(
            "runtime.ui.telegram.discharge_cc_wizard.selected_battery_for_user",
            return_value=record("other-battery"),
        ):
            msg = FakeMessage("3,6 1,75 60 8 40")
            assert await wizard.consume(msg, now=101)
            assert "изменилась" in msg.replies[-1][0]
        wizard.begin(11, "leoch72", Scope.CELL, now=100)
        expired = FakeMessage("3,6 1,75 60 8 40")
        assert await wizard.consume(expired, now=1000)
        assert "устарела" in expired.replies[-1][0]
    asyncio.run(_case())



def test_canonical_text_ingress_optional_hook_priority():
    from runtime.ui.telegram.ingress import install_text_message_handler

    class Router:
        def message(self, _filter):
            return lambda handler: handler

    calls = []

    async def handled(message):
        calls.append(("optional", message.text))
        return message.text == "cc numbers"

    async def dialog(message):
        calls.append(("dialog", message.text))

    async def capacity(message, profile, user_id):
        calls.append(("capacity", profile))

    handler = install_text_message_handler(
        Router(), check_chat=lambda msg: _allow(msg),
        awaiting_capacity={},
        parse_off_command=lambda text: None,
        update_condition=lambda _: True,
        save_condition=lambda: None,
        clear_condition=lambda: None,
        set_last_chat=lambda _: None,
        get_capacity_handler=lambda: capacity,
        get_dialog_handler=lambda: dialog,
        parse_mode="HTML",
        get_optional_text_handler=lambda: handled,
    )

    async def case():
        await handler(FakeMessage("cc numbers"))
        await handler(FakeMessage("chat"))
    asyncio.run(case())
    assert calls == [
        ("optional", "cc numbers"),
        ("optional", "chat"),
        ("dialog", "chat"),
    ]


async def _allow(message):
    return True
