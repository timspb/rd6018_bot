"""Selected-battery goal picker on the existing Telegram router.

Shares battery selection, initial live assessment and the real native recipe
catalog. No separate program storage, START endpoint or technical-ID input.
"""
from __future__ import annotations

from html import escape
from typing import Any

from aiogram import F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from application.service_program_preview import (
    GOALS, GOAL_LABELS as _TITLES, preview_service_program,
)
from application.initial_service_assessment_query import query_initial_service_for_operator
from runtime.ui.telegram.battery_selection import selected_battery_for_user


def service_goal_markup():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=_TITLES[goal],
                              callback_data="battery_service:"+goal)]
        for goal in GOALS
    ])


async def render_selected_service_goal(app: Any, user_id: int, goal: str) -> str:
    record=selected_battery_for_user(user_id)
    if record is None:
        return "Сначала выберите АКБ в существующем списке аккумуляторов."
    assessment=await query_initial_service_for_operator(
        app=app,battery_id=record.identity.battery_id)
    choice=preview_service_program(record.identity,assessment,goal)
    stages=" → ".join(choice.stage_names)
    return (
        f"<b>{escape(_TITLES[goal])}</b> · {escape(choice.battery_id)}\n"
        f"Диагностика: {escape(assessment.strategy.value)}; "
        f"достоверность: {escape(assessment.confidence.value)}\n"
        f"Программа: {escape(stages)}\n"
        f"Native-рецепт: {escape(choice.recipe_id or 'не выбран')}\n"
        f"Состояние: {escape(choice.status)}\n"
        f"{escape(choice.next_action)}\n"
        "Выбор цели не запускает оборудование."
    )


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
            rendered=await render_selected_service_goal(app,uid,arg)
        except (ValueError, KeyError, OSError):
            rendered="Данные методики недоступны; программа не выбрана."
        await message.answer(rendered,parse_mode="HTML",
                             reply_markup=service_goal_markup())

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
            if goal not in GOALS:
                return
            uid=getattr(getattr(call,"from_user",None),"id",0) or 0
            try:
                rendered=await render_selected_service_goal(app,uid,goal)
            except (ValueError, KeyError, OSError):
                rendered="Данные методики недоступны; программа не выбрана."
            await call.message.answer(rendered,parse_mode="HTML",
                                      reply_markup=service_goal_markup())

    app._service_program_route_installed=True
