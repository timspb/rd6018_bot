"""Selected-battery goal picker on the existing Telegram router.

Shares battery selection, initial live assessment and the real native recipe
catalog. No separate program storage, START endpoint or technical-ID input.
"""
from __future__ import annotations

from html import escape
import sqlite3
from typing import Any

from aiogram import F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from application.service_program_preview import (
    GOALS, GOAL_LABELS as _TITLES, ServiceProgramPreview,
    preview_service_program,
)
from application.initial_service_assessment_query import query_initial_service_for_operator
from runtime.ui.telegram.battery_selection import selected_battery_for_user


def service_goal_markup(*, chosen_goal: str | None = None,
                        assessment_strategy: str | None = None,
                        preview: ServiceProgramPreview | None = None):
    """Reuse the already installed registered-battery START wizard.

    The button only opens pending preflight: it is not START, does not enable
    hardware, and cannot bypass the existing confirmation or physical gates.
    """
    rows = [
        [InlineKeyboardButton(text=_TITLES[goal],
                              callback_data="battery_service:"+goal)]
        for goal in GOALS
    ]
    reviewed_next = (
        chosen_goal == "normal" and assessment_strategy not in (
            None, "UNKNOWN", "STOP", "USE")
        or chosen_goal in ("recovery","conditioning")
        and assessment_strategy == "RECOVERY_REVIEW"
        and isinstance(preview, ServiceProgramPreview)
        and preview.goal == chosen_goal
        and preview.recipe_id is not None
        and preview.status == "METHOD_REVIEW_REQUIRED"
    )
    if reviewed_next:
        rows.append([InlineKeyboardButton(
            text="К штатному мастеру START (проверка и подтверждение)",
            callback_data="v2_bat_intent_"+chosen_goal)])
    if chosen_goal == "diagnostic":
        rows.append([InlineKeyboardButton(
            text="Измерения и первичная диагностика",
            callback_data="battery_service:inspect")])
    elif chosen_goal == "capacity":
        rows.append([InlineKeyboardButton(
            text="Текущая проверенная пара ёмкости Qout",
            callback_data="battery_service:history")])
        # RD-only model charging is a useful *preparation* even while the
        # BW600 experiment is on HOLD. It never asserts endpoint/REST or
        # grants an experimental LOAD START.
        if assessment_strategy in ("OBSERVE", "ORDINARY_CHARGE", "DIAGNOSTIC"):
            rows.append([InlineKeyboardButton(
                text="Подготовительный заряд RD6018 (штатный мастер)",
                callback_data="v2_bat_intent_normal")])
    if chosen_goal in GOALS:
        rows.append([InlineKeyboardButton(
            text="Наблюдения отдыха после OFF",
            callback_data="battery_service:rest")])
    if chosen_goal in GOALS:
        rows.append([InlineKeyboardButton(
            text="История зарядных циклов АКБ",
            callback_data="battery_service:cycles")])
    if chosen_goal in GOALS:
        rows.append([InlineKeyboardButton(
            text="Готовность к контрольному разряду",
            callback_data="battery_service:preparation")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _selected_goal_view(
    app: Any, user_id: int, goal: str
) -> tuple[str, str, ServiceProgramPreview | None]:
    record=selected_battery_for_user(user_id)
    if record is None:
        return "Сначала выберите АКБ в существующем списке аккумуляторов.", "UNKNOWN", None
    assessment=await query_initial_service_for_operator(
        app=app,battery_id=record.identity.battery_id)
    choice=preview_service_program(record.identity,assessment,goal)
    from runtime.ui.telegram.service_program_view import format_service_program_preview
    return (
        format_service_program_preview(choice, assessment),
        assessment.strategy.value, choice,
    )


async def render_selected_service_goal(app: Any, user_id: int, goal: str) -> str:
    text, _, _ = await _selected_goal_view(app, user_id, goal)
    return text


def install_service_program_route(app: Any):
    if getattr(app,"_service_program_route_installed",False):
        return

    @app.router.message(Command("battery_program"))
    async def battery_program(message: Any):
        if not await app._check_chat_and_respond(message):
            return
        user=getattr(message,"from_user",None)
        uid=getattr(user,"id",0) or 0
        if selected_battery_for_user(uid) is None:
            await message.answer(
                "Сначала выберите АКБ в существующем списке аккумуляторов.",
                parse_mode=None)
            return
        arg=(message.text or "").partition(" ")[2].strip().lower()
        if arg not in GOALS and arg:
            await message.answer(
                "Выберите цель обслуживания кнопкой ниже.",
                reply_markup=service_goal_markup(),parse_mode=None)
            return
        if not arg:
            await message.answer(
                "Выберите цель для выбранной АКБ. Диагностика обязательна "
                "перед применением программы.",
                reply_markup=service_goal_markup(),parse_mode=None)
            return
        try:
            rendered,strategy,choice=await _selected_goal_view(app,uid,arg)
        except (ValueError, KeyError, OSError, sqlite3.DatabaseError):
            rendered,strategy,choice="Данные методики недоступны; программа не выбрана.","UNKNOWN",None
        await message.answer(rendered,parse_mode="HTML",
                             reply_markup=service_goal_markup(
                                 chosen_goal=arg,assessment_strategy=strategy,
                                 preview=choice))

    # Small source-only test routers expose message() but not callback_query().
    # Production aiogram has both, and retains the same single router owner.
    callback_register = getattr(app.router, "callback_query", None)
    if callback_register is not None:
        @callback_register(F.data.startswith("battery_service:"))
        async def battery_program_choice(call: Any):
            if not await app._check_chat_and_respond(call):
                return
            goal=(call.data or "").partition(":")[2]
            answer=getattr(call,"answer",None)
            if callable(answer):
                await answer()
            uid=getattr(getattr(call,"from_user",None),"id",0) or 0
            if goal == "menu":
                if selected_battery_for_user(uid) is None:
                    await call.message.answer(
                        "Сначала выберите АКБ в существующем списке аккумуляторов.",
                        parse_mode=None)
                else:
                    await call.message.answer(
                        "Выберите цель обслуживания выбранной АКБ.",
                        reply_markup=service_goal_markup(), parse_mode=None)
                return
            if goal in ("inspect","history","rest","cycles","preparation"):
                record=selected_battery_for_user(uid)
                if record is None:
                    await call.message.answer(
                        "Сначала выберите АКБ в существующем списке аккумуляторов.",
                        parse_mode=None)
                    return
                try:
                    if goal == "inspect":
                        from runtime.ui.telegram.service_assessment_view import (
                            render_initial_service_assessment,
                        )
                        assessment=await query_initial_service_for_operator(
                            app=app,battery_id=record.identity.battery_id)
                        rendered=render_initial_service_assessment(
                            record.identity.battery_id,assessment)
                    elif goal == "history":
                        from battery_registry import latest_service_review
                        from runtime.ui.telegram.service_assessment_view import (
                            render_capacity_pair_summary,
                        )
                        reviewed=await latest_service_review(record.identity.battery_id)
                        rendered=render_capacity_pair_summary(reviewed)
                    elif goal=="rest":
                        from application.service_relaxation_query import (
                            latest_relaxation_by_battery,
                        )
                        from runtime.ui.telegram.service_program_view import (
                            format_relaxation_summary,
                        )
                        record_rest=await latest_relaxation_by_battery(
                            record.identity.battery_id)
                        rendered=format_relaxation_summary(record_rest)
                    elif goal=="preparation":
                        from application.service_charge_preparation_query import (
                            query_selected_charge_preparation,
                        )
                        from runtime.ui.telegram.charge_preparation_view import (
                            render_charge_preparation_status,
                        )
                        status=await query_selected_charge_preparation(record.identity)
                        rendered=render_charge_preparation_status(status)
                    else:
                        from battery_registry import list_recovery_cycles
                        from runtime.ui.telegram.service_program_view import (
                            format_charge_cycle_history,
                        )
                        cycle_rows=await list_recovery_cycles(
                            record.identity.battery_id,limit=3)
                        if cycle_rows:
                            rendered=format_charge_cycle_history(
                                record.identity.battery_id,cycle_rows)
                        else:
                            # Production recovery_cycles may be empty while
                            # the original trace journal has real MAIN data.
                            # Show observed traces, never fabricate a completed
                            # cycle or a reviewed model endpoint.
                            from application.service_charge_trace_query import (
                                latest_trace_sessions_for_battery,
                            )
                            from runtime.ui.telegram.service_program_view import (
                                format_charge_trace_history,
                            )
                            traces=await latest_trace_sessions_for_battery(
                                record.identity.battery_id,limit=3)
                            rendered=format_charge_trace_history(
                                record.identity.battery_id,traces)
                except (ValueError, KeyError, OSError, sqlite3.DatabaseError):
                    rendered="Проверенные данные недоступны; измерение не создавалось."
                await call.message.answer(rendered,parse_mode="HTML",
                                          reply_markup=service_goal_markup(
                                              chosen_goal="capacity" if goal=="history"
                                              else "diagnostic"))
                return
            if goal not in GOALS:
                return
            try:
                rendered,strategy,choice=await _selected_goal_view(app,uid,goal)
            except (ValueError, KeyError, OSError, sqlite3.DatabaseError):
                rendered,strategy,choice="Данные методики недоступны; программа не выбрана.","UNKNOWN",None
            await call.message.answer(rendered,parse_mode="HTML",
                                      reply_markup=service_goal_markup(
                                          chosen_goal=goal,assessment_strategy=strategy,
                                      preview=choice))

    app._service_program_route_installed=True
