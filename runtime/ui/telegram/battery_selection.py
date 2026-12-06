"""Telegram battery selection callbacks, process-local selection state and buttons.

Callback token encoding is unchanged for previously sent messages. The selected
BatteryRecord remains the exact registry object used by existing callers.
"""
from __future__ import annotations

import hashlib
import html
from typing import Any, Callable, Optional

from aiogram import F
from aiogram.filters import Command
import time
from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from battery_registry import BatteryRecord, record_service_review, latest_service_review
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import ServiceReviewEvidence, FunctionalAssessment
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from battery_catalog import list_batteries
from ui_support import battery_button_label, profile_for_chemistry


_battery_pages: dict[int, list[BatteryRecord]] = {}
_selected_battery: dict[int, BatteryRecord] = {}


def _battery_callback_token(battery_id: str) -> str:
    """Return a short deterministic identity token safe for Telegram callbacks."""
    return hashlib.sha256(str(battery_id).encode("utf-8")).hexdigest()[:12]


def _battery_callback_data(record: BatteryRecord) -> str:
    return f"v2_battery_id_{_battery_callback_token(record.identity.battery_id)}"


def _battery_rows(records: list[BatteryRecord]) -> list[list[InlineKeyboardButton]]:
    return [
        [InlineKeyboardButton(text=battery_button_label(record), callback_data=_battery_callback_data(record))]
        for record in records
    ]


async def resolve_battery_callback(raw: str, user_id: int) -> Optional[BatteryRecord]:
    """Resolve durable callbacks first, retaining legacy page indexes."""
    if raw.startswith("id_"):
        token = raw[3:]
        records = await list_batteries(limit=200)
        return next(
            (
                record
                for record in records
                if profile_for_chemistry(record.identity.chemistry)
                and _battery_callback_token(record.identity.battery_id) == token
            ),
            None,
        )
    if not raw.isdigit():
        return None
    idx = int(raw)
    records = _battery_pages.get(user_id) or []
    if idx < 0 or idx >= len(records):
        records = [
            record for record in await list_batteries(limit=200)
            if profile_for_chemistry(record.identity.chemistry)
        ]
        _battery_pages[user_id] = records
    return records[idx] if 0 <= idx < len(records) else None


def selected_battery_for_user(user_id: int) -> Optional[BatteryRecord]:
    return _selected_battery.get(int(user_id))


def parse_service_review(text: str):
    fields = [v.strip() for v in text.split("|")]
    if len(fields) not in (11, 12):
        raise ValueError("Нужно 11 полей через | (12 для численной области DESULF); неизвестное значение — unknown, пустая ссылка — пустое поле.")
    battery_id, intent, scope, function, history, defect, *refs = fields
    if not battery_id or intent not in {"recovery", "conditioning"}:
        raise ValueError("Укажите ID АКБ и recovery или conditioning.")
    if scope != "default":
        parts = scope.split(":")
        if (len(parts) != 3 or parts[0] not in {"native", "step"} or not parts[1]
                or not parts[2].isdigit() or int(parts[2]) <= 0
                or str(int(parts[2])) != parts[2]):
            raise ValueError("Программа: default, native:имя:версия или step:имя:версия.")
    defects = {"clear": False, "danger": True, "unknown": None}
    if defect not in defects:
        raise ValueError("Дефект: clear, danger или unknown.")
    domain = None
    if len(refs) == 6:
        limits = refs.pop().split()
        if len(limits) != 5 or scope == "default":
            raise ValueError("DESULF: Umax Imax tmax(с) Ahmax Whmax и версия программы.")
        try:
            domain = DesulfationResearchDomain(refs[3], *(float(x.replace(",", ".")) for x in limits))
        except ValueError as exc:
            raise ValueError("DESULF: нужны пять конечных положительных пределов и обоснование.") from exc
    evidence = ServiceReviewEvidence(
        FunctionalAssessment(function.upper()), history, defects[defect], *refs,
        desulfation_domain=domain,
    )
    return battery_id, ChargeIntent(intent), scope, evidence


_SERVICE_REVIEW_HELP = (
    "Оценка АКБ для восстановления: /recovery_review ID — показать.\n"
    "Запись: /recovery_review ID | recovery/conditioning | default | "
    "insufficient/adequate/unknown | ordinary_charge/confirmed_loss/unknown | "
    "clear/danger/unknown | результат функции | история | метод | пределы | осмотр.\n"
    "Последние 5 полей — ссылки или описания фактических данных; пустое поле = нет данных. "
    "Для своей программы: native:имя:версия или step:имя:версия.\n"
    "Для НИР необязательное 12-е поле: Umax(В) Imax(А) tmax(с) Ahmax Whmax через пробел. "
    "Численная область сохраняется для оценки; исполнение с таким бюджетом пока не подключено."
)


def install_battery_add_route(
    app: Any,
    *,
    new_battery_input: set[int],
    acknowledge: Callable[..., Any],
    answer: Callable[..., Any],
    fallback_handler: Callable[[Any], Any],
    parse_battery: Callable[[str], Any],
    save_battery: Callable[..., Any],
    list_saved_batteries: Callable[..., Any],
    format_battery_card: Callable[[BatteryRecord], str],
    battery_rows: Callable[[list[BatteryRecord]], list[list[InlineKeyboardButton]]],
    charge_callback_data: str,
) -> None:
    """Own battery-add callback and its free-text continuation."""
    if getattr(app, "_battery_add_route_installed", False):
        return

    from runtime.ui.telegram.p11_review_route import install_p11_review_route
    install_p11_review_route(app)

    @app.router.message(Command("battery_replace"))
    async def battery_replace_handler(message: Any) -> None:
        """Register a NEW physical specimen under the same existing card ID.

        Unlike editing the card, this explicit operation rotates instance_id.
        Source records remain archived and are excluded from current D18.
        """
        if not await app._check_chat_and_respond(message):
            return
        identifier=(message.text or "").partition(" ")[2].strip()
        if not identifier or any(x.isspace() for x in identifier):
            await message.answer(
                "Замена физического экземпляра: /battery_replace ID_АКБ. "
                "История прежнего экземпляра сохранится в архиве.",
                parse_mode=None)
            return
        from application.battery_physical_replacement import (
            replace_registered_physical_battery,
        )
        try:
            changed=await replace_registered_physical_battery(
                app,identifier,now_s=time.time())
        except (ValueError,RuntimeError) as exc:
            await message.answer(str(exc),parse_mode=None)
            return
        except Exception:
            await message.answer(
                "Замена не подтверждена; реестр и состояние сессии требуют проверки.",
                parse_mode=None)
            return
        # A physical specimen replacement invalidates all cached selections
        # and page views for that card, not only the operator who invoked it.
        for uid,selected in tuple(_selected_battery.items()):
            if (selected is not None
                    and selected.identity.battery_id==identifier):
                _selected_battery[uid]=changed
        _battery_pages.clear()
        await message.answer(
            "Физический экземпляр АКБ "+identifier+" заменён. "
            "Старая история сохранена в архиве; текущие D01/SG/D18 "
            "не наследуются. Для работы используется новая диагностика.",
            parse_mode=None)

    @app.router.message(Command("battery_capacity"))
    async def battery_capacity_handler(message: Any) -> None:
        """The selected real battery's current D18 capacity before/after card."""
        if not await app._check_chat_and_respond(message):
            return
        user_id=message.from_user.id if message.from_user else 0
        record=selected_battery_for_user(user_id)
        if record is None:
            await message.answer(
                "Select a registered battery first. No battery ID is required.",
                parse_mode=None)
            return
        try:
            stored=await latest_service_review(record.identity.battery_id)
            from runtime.ui.telegram.service_assessment_view import render_capacity_pair_summary
            text=render_capacity_pair_summary(stored)
            await message.answer(text,parse_mode=ParseMode.HTML)
        except Exception:
            await message.answer("Current capacity review unavailable; no "
                                 "measurement or START authorization inferred.",
                                 parse_mode=None)

    @app.router.message(Command("recovery_review"))
    async def recovery_review_handler(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        body = (message.text or "").partition(" ")[2].strip()
        if not body:
            await message.answer(_SERVICE_REVIEW_HELP)
            return
        try:
            if "|" in body:
                battery_id, intent, scope, evidence = parse_service_review(body)
                review_id = await record_service_review(
                    battery_id, intent=intent, recipe_scope=scope,
                    evidence=evidence, reviewed_at=time.time(),
                )
                await message.answer(f"Оценка №{review_id} сохранена. Заряд не запущен.")
                return
            review = await latest_service_review(body)
            if review is None:
                await message.answer("Оценки нет. " + _SERVICE_REVIEW_HELP)
                return
            status = review.evidence.assess(review.identity, review.intent).value if review.current else "REVIEW_REQUIRED"
            e = review.evidence
            text = (f"{body}: оценка №{review.review_id} · {status}\n"
                    f"{review.intent.value} · {review.recipe_scope}\n"
                    f"Функция: {e.function.value} — {e.function_reference or 'нет данных'}\n"
                    f"История: {e.history_kind} — {e.history_reference or 'нет данных'}\n"
                    f"Метод: {e.method_reference or 'нет данных'}\n"
                    f"Область: {e.domain_reference or 'нет данных'}\n"
                    f"Осмотр: {e.defect_reference or 'нет данных'}\n"
                    "Это оценка, не подтверждение безопасности или запуска.")
            if e.desulfation_domain is not None:
                d = e.desulfation_domain
                text += (f"\nDESULF: пределы {d.max_voltage_v:g} В; {d.max_current_a:g} А; "
                         f"{d.max_active_s:g} с; {d.max_ah:g} А·ч; {d.max_wh:g} Вт·ч."
                         "\nИсследовательская область; автоматическое исполнение пока не подключено.")
            # P11 has its own reviewed evidence, not an implicit DESULF
            # capability. Show it without implying executable START/ON.
            if e.p11_diagnostic_off_reference:
                text += ("\nP11 reviewed OFF reason: "
                         + e.p11_diagnostic_off_reference
                         + "\nP11 START/admission: NOT ESTABLISHED; review alone cannot run recovery")
            elif e.reviewed_budget is not None:
                text += "\nP11 diagnostic OFF reason: NOT REVIEWED"
            await message.answer(text[:3900], parse_mode=None)
        except (ValueError, KeyError) as exc:
            await message.answer(str(exc))
        except Exception:
            await message.answer("Не удалось прочитать или записать оценку АКБ.")

    @app.router.callback_query(F.data == "v2_battery_add")
    async def battery_add_handler(call: Any) -> None:
        if not await app._check_chat_and_respond(call):
            return
        await acknowledge(call)
        user_id = call.from_user.id if call.from_user else 0
        new_battery_input.add(user_id)
        await answer(
            call,
            "<b>➕ Добавить АКБ</b>\n"
            "Введите одной строкой:\n"
            "<code>ID | AGM/EFB/Ca/Ca | Ah | Производитель | Модель</code>\n"
            "Например:\n<code>varta70 | AGM | 70 | Varta | Silver Dynamic AGM</code>\n"
            "Если под тем же ID установлена ДРУГАЯ физическая АКБ, используйте "
            "<code>/battery_replace ID_АКБ</code> — архив сохранится.",
        )

    async def handle_battery_add_input(message: Any) -> None:
        user_id = message.from_user.id if message.from_user else 0
        if user_id not in new_battery_input:
            await fallback_handler(message)
            return
        try:
            identity, lifecycle = parse_battery(message.text or "")
            await save_battery(identity, lifecycle)
        except Exception as exc:
            await message.answer(
                f"❌ {html.escape(str(exc))}\n"
                "Формат: <code>ID | AGM/EFB/Ca/Ca | Ah | Производитель | Модель</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        new_battery_input.discard(user_id)
        records = await list_saved_batteries(limit=50)
        created = next(
            (item for item in records if item.identity.battery_id == identity.battery_id),
            None,
        )
        visible_records = [
            item for item in records if profile_for_chemistry(item.identity.chemistry)
        ]
        _battery_pages[user_id] = visible_records
        rows = battery_rows(visible_records)
        rows.append([InlineKeyboardButton(text="➕ Добавить АКБ", callback_data="v2_battery_add")])
        rows.append([InlineKeyboardButton(text="⬅️ Режимы", callback_data=charge_callback_data)])
        text = (
            (format_battery_card(created) if created else
             f"✅ АКБ <code>{html.escape(identity.battery_id)}</code> сохранена.")
            + "\n<b>Выберите АКБ:</b>"
        )
        await message.answer(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )

    app._battery_add_handler = battery_add_handler
    app.handle_battery_add_input = handle_battery_add_input
    app._battery_add_route_installed = True
