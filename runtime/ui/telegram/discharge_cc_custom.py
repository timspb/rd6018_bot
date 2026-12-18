"""Custom CC input via existing Telegram command router; read-only draft.

No message catch-all, no new bot and no actuator. Dedicated command avoids
intercepting the canonical charge/AI/capacity free-text owner.
"""
from __future__ import annotations

from html import escape
from typing import Any

from aiogram.filters import Command

from runtime.discharge.cc_custom_input import parse_custom_cc, resolve_custom_draft
from runtime.discharge.cc_profiles import BatteryCCSource
from runtime.ui.telegram.battery_selection import selected_battery_for_user


HELP = (
    "⚙️ <b>Произвольный разряд — параметры</b>\n"
    "Выберите АКБ в общем реестре и отправьте:\n"
    "<code>/bwcc_set PACK 3,6 10,5 120 10 150</code>\n"
    "или для одной банки:\n"
    "<code>/bwcc_set CELL 3,6 1,75 120 10 20</code>\n"
    "Порядок: объект, ток (А), Ucut (В), максимум времени (мин), "
    "лимит Ah, лимит Wh.\n"
    "⚠️ Это подготовка плана; физический START отсутствует."
)


def format_draft_message(draft, *, provisional: bool = True) -> str:
    p = draft.profile
    text = (
        f"<b>🔻 CC — {escape(p.battery_id)}</b>\n"
        f"Объект: {'одна банка' if p.scope.value == 'CELL' else 'АКБ'}\n"
        f"Ток: <b>{p.current_a:g} А</b>\n"
        f"Окончание: <b>{p.cutoff_v:g} В</b>\n"
        f"Максимальная длительность: {draft.max_wall_s/60:g} мин\n"
        f"Бюджеты: {draft.max_ah:g} А·ч / {draft.max_wh:g} Вт·ч\n"
        "Профиль: произвольный, не сертифицированное измерение C20.\n"
        "⛔ START недоступен: нужен допуск BW600, местной отсечки и OFF."
    )
    if provisional:
        text += ("\nℹ️ Число банок и номинал в текущем реестре "
                 "ещё не подтверждены как метаданные профиля.")
    return text


def install_custom_cc_command(app: Any) -> None:
    @app.router.message(Command("bwcc_set"))
    async def bwcc_set(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        user = getattr(message, "from_user", None)
        record = selected_battery_for_user(getattr(user, "id", 0) or 0)
        if record is None:
            await message.answer(
                "Сначала выберите АКБ в штатном реестре.\n" + HELP,
                parse_mode="HTML",
            )
            return
        try:
            request = parse_custom_cc(message.text or "")
            source = BatteryCCSource(
                battery_id=record.identity.battery_id,
                c20_ah=float(record.identity.nominal_capacity_ah),
                series_cells=6,
                nominal_pack_v=12.,
                profile_reference="provisional:12V-SLI-6cells",
            )
            draft = resolve_custom_draft(source, request)
        except (ValueError, TypeError, AttributeError):
            await message.answer(
                "Не удалось разобрать безопасный профиль.\n" + HELP,
                parse_mode="HTML",
            )
            return
        await message.answer(format_draft_message(draft), parse_mode="HTML")
