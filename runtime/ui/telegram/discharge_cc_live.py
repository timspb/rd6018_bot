"""Read-only live BW600 status through the existing Telegram router."""
from __future__ import annotations

from aiogram import F
from aiogram.filters import Command

from integrations.bw600_cc.native_live import read_bw600_native_once

CALLBACK = "bwcc:live"


async def send_live(app, message):
    try:
        # Finite on-demand observation; no persistent secondary transport owner
        # and no MCU SET/STOP/RUN commands. Panel operation is unaffected.
        result = await read_bw600_native_once()
        text = result.format_telegram()
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        # No secrets/connection strings in a Telegram error response.
        text = (
            "<b>BW600 Native недоступен</b>\n"
            "Проверьте связь устройства и конфигурацию Native API.\n"
            "Панель разрядника продолжает работать самостоятельно."
        )
    await message.answer(text, parse_mode="HTML")


def install_live_status(app):
    @app.router.message(Command("bwcc_live"))
    async def command(message):
        if not await app._check_chat_and_respond(message):
            return
        await send_live(app, message)

    @app.router.callback_query(F.data == CALLBACK)
    async def button(call):
        if not await app._check_chat_and_respond(call):
            return
        await call.answer()
        await send_live(app, call.message)
