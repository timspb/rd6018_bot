"""Telegram read-only initial assessment and operator evidence input.

Installs into the existing Telegram router; it does not own an actuator,
a charging task, a journal or a second diagnostic engine.
"""
from __future__ import annotations

import time
from typing import Any

from aiogram.filters import Command

from application.initial_service_assessment_input import parse_initial_service_review
from application.initial_service_assessment_query import query_initial_service_for_operator
from application.service_charge_need_record import update_charge_need
from battery_registry import record_service_review
from pb_domain import ChargeIntent
from runtime.ui.telegram.service_assessment_view import render_initial_service_assessment

_HELP = (
    "Первичная оценка ДО выбора программы:\n"
    "/battery_assess — текущая выбранная АКБ, измерения и решение.\n"
    "/battery_need да/нет/неизвестно — простой ввод потребности в заряде "
    "для выбранной АКБ; либо /battery_need ID да.\n"
    "/service_assess ID | adequate/insufficient/unknown | yes/no/unknown | "
    "danger/clear/unknown | ссылка_функция | ссылка_заряд | ссылка_дефект\n"
    "Для UNKNOWN укажите -. Для подтверждённого ответа обязательна "
    "ссылка на независимое наблюдение/методику. Значение не выводится "
    "автоматически из U, плотности или факта завершения заряда."
)


def install_initial_service_assessment_route(app: Any) -> None:
    if getattr(app, "_initial_service_assessment_route_installed", False):
        return

    @app.router.message(Command("battery_assess"))
    async def _show_initial_service(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        identity = (message.text or "").partition(" ")[2].strip()
        if not identity:
            # The operator's existing battery selection is process-scoped;
            # this command never changes that selection.
            from runtime.ui.telegram.battery_selection import selected_battery_for_user
            user = getattr(message, "from_user", None)
            selected = selected_battery_for_user(getattr(user, "id", 0) or 0)
            identity = selected.identity.battery_id if selected is not None else ""
        if not identity:
            await message.answer(_HELP, parse_mode=None)
            return
        try:
            report = await query_initial_service_for_operator(app=app, battery_id=identity)
        except (KeyError, ValueError, OSError):
            await message.answer("АКБ или текущие диагностические сведения недоступны.", parse_mode=None)
            return
        await message.answer(render_initial_service_assessment(identity, report),
                             parse_mode="HTML")

    @app.router.message(Command("service_assess"))
    async def _record_initial_service(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        payload = (message.text or "").partition(" ")[2].strip()
        if not payload:
            await message.answer(_HELP, parse_mode=None)
            return
        try:
            battery_id, evidence = parse_initial_service_review(payload)
            review_id = await record_service_review(
                battery_id, intent=ChargeIntent.NORMAL,
                recipe_scope="default", evidence=evidence, reviewed_at=time.time())
        except (ValueError, KeyError) as exc:
            await message.answer(f"Оценка не записана: {exc}\n{_HELP}", parse_mode=None)
            return
        except Exception:
            await message.answer("Оценка не записана: реестр недоступен.", parse_mode=None)
            return
        await message.answer(
            f"Первичная оценка АКБ {battery_id}: запись #{review_id}. "
            "Это диагностическая запись, не START и не команда оборудованию. "
            f"Посмотреть решение: /battery_assess {battery_id}", parse_mode=None)

    @app.router.message(Command("battery_need"))
    async def _record_charge_need(message: Any) -> None:
        """Optional brief operator assessment; automatically reference the message.

        This never measures SOC or authorizes START. Most available data are
        fetched by /battery_assess without operator transcription.
        """
        if not await app._check_chat_and_respond(message):
            return
        words = (message.text or "").partition(" ")[2].strip().split()
        values = {"да": True, "нет": False, "неизвестно": None,
                  "yes": True, "no": False, "unknown": None}
        if not words or words[-1].lower() not in values:
            await message.answer(_HELP, parse_mode=None)
            return
        if len(words) == 1:
            from runtime.ui.telegram.battery_selection import selected_battery_for_user
            user = getattr(message, "from_user", None)
            selected = selected_battery_for_user(getattr(user, "id", 0) or 0)
            battery_id = selected.identity.battery_id if selected is not None else ""
        else:
            battery_id = " ".join(words[:-1]).strip()
        if not battery_id:
            await message.answer(
                "Сначала выберите АКБ в существующем меню либо укажите её ID.\n" + _HELP,
                parse_mode=None)
            return
        need = values[words[-1].lower()]
        chat = getattr(message, "chat", None)
        chat_id = getattr(chat, "id", None)
        msg_id = getattr(message, "message_id", None)
        if type(chat_id) is not int or type(msg_id) is not int or msg_id <= 0:
            await message.answer("Источник сообщения не подтверждён. Запись не изменена.",
                                 parse_mode=None)
            return
        try:
            receipt = await update_charge_need(
                battery_id=battery_id, need=need,
                source_reference=f"operator_message:{chat_id}:{msg_id}",
                reviewed_at=time.time(),
            )
        except (KeyError, ValueError) as exc:
            await message.answer(f"Оценка не записана: {exc}", parse_mode=None)
            return
        except Exception:
            await message.answer("Оценка не записана: реестр недоступен.",
                                 parse_mode=None)
            return
        label = "да" if need is True else "нет" if need is False else "неизвестно"
        repeat = " (уже учтено)" if receipt.repeated else ""
        await message.answer(
            f"АКБ {battery_id}: потребность в заряде — {label}{repeat}. "
            "Источник — ваше сообщение, не измерение SOC. "
            "Программа и безопасность определяются штатными владельцами. "
            f"Текущая оценка: /battery_assess {battery_id}",
            parse_mode=None)

    app._initial_service_assessment_route_installed = True
