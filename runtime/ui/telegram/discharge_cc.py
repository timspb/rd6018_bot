"""Optional read-only BW600 discharge menu on the *existing* Telegram router.

Composes normal dashboard keyboard and selected-battery registry. Hardware
execution remains forbidden; opt-in preview is not an actuator admission.
"""
from __future__ import annotations

from html import escape
from typing import Any

from aiogram import F
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, Scope, menu_modes, resolve_cc,
)
from runtime.ui.telegram.battery_selection import selected_battery_for_user
from runtime.ui.telegram.details import HOME_CALLBACK_DATA


ENTRY = "bwcc:menu"
MODE_PREFIX = "bwcc:mode:"


def discharge_menu() -> InlineKeyboardMarkup:
    modes = menu_modes()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📡 BW600 сейчас", callback_data="bwcc:live")],
        [InlineKeyboardButton(text="📏 По ГОСТ",
                              callback_data=MODE_PREFIX + "PACK:STANDARD")],
        [InlineKeyboardButton(text="⚙️ Произвольный",
                              callback_data=MODE_PREFIX + "PACK:CUSTOM")],
        [InlineKeyboardButton(text="🔬 Одна банка", callback_data="bwcc:cell")],
        [InlineKeyboardButton(text="🔋 Выбрать АКБ", callback_data="v2_batteries")],
        [InlineKeyboardButton(text="⬅ К панели", callback_data=HOME_CALLBACK_DATA)],
    ])


def discharge_cell_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📏 По ГОСТ · одна банка",
                              callback_data=MODE_PREFIX + "CELL:STANDARD")],
        [InlineKeyboardButton(text="⚙️ Произвольный · одна банка",
                              callback_data=MODE_PREFIX + "CELL:CUSTOM")],
        [InlineKeyboardButton(text="⬅ К разряду", callback_data=ENTRY)],
    ])


def _preview(record: Any, scope: Scope, kind: ProfileKind,
             reviewed_source: BatteryCCSource | None = None) -> str:
    if record is None:
        return ("<b>🔻 Разряд</b>\nСначала выберите АКБ в общем реестре. "
                "Доступен только просмотр; START не подключён.")
    identity = record.identity
    name = escape(str(identity.battery_id))
    header = f"<b>🔻 Разряд: {name}</b>\nОбъект: {'одна банка' if scope is Scope.CELL else 'АКБ'}."
    if kind is ProfileKind.CUSTOM:
        scope_label = "CELL" if scope is Scope.CELL else "PACK"
        cutoff_example = "1,75" if scope is Scope.CELL else "10,5"
        return (header + "\nПроизвольный CC: ток, Ucut, время и лимиты "
                "задаются оператором.\nВведите команду, например: "
                f"<code>/bwcc_set {scope_label} 3,6 {cutoff_example} "
                "120 10 150</code>\n"
                "Это расчётный план, физический START пока не подключён.")
    # Registry currently has capacity but not an explicit N/C20/nominal-V
    # authority. This is a clearly marked 12V/6-cell *calculation preview*.
    source = reviewed_source or BatteryCCSource(
        battery_id=str(identity.battery_id),
        c20_ah=float(identity.nominal_capacity_ah),
        series_cells=6,
        nominal_pack_v=12.,
        profile_reference="provisional:12V-SLI-C20-6cells",
    )
    result = resolve_cc(source, CCSelection(scope, ProfileKind.STANDARD))
    profile_info = (
        f"\nПроверенный профиль: {escape(source.profile_reference)}; "
        f"{source.nominal_pack_v:g} В, {source.series_cells} банок."
        if reviewed_source is not None else
        "\n⚠️ ПРЕДВАРИТЕЛЬНО: предположены 12 В / 6 банок. "
        "Нужны подтверждённые характеристики и метод C20."
    )
    return (header
            + f"\nПаспортная ёмкость (условно C20): {source.c20_ah:g} А·ч"
            + f"\nРасчётный ток C20: <b>{result.current_a:g} А</b>"
            + f"\nРасчётная отсечка: <b>{result.cutoff_v:g} В</b>"
            + profile_info
            + "\nСоблюдение ГОСТ и безопасность оборудования не подтверждены."
            + "\nSTART отсутствует до аппаратной приёмки.")


def add_discharge_button(markup: InlineKeyboardMarkup) -> InlineKeyboardMarkup:
    """Append read-only navigation without replacing existing dashboard rows."""
    rows = [list(row) for row in markup.inline_keyboard]
    if not any(button.callback_data == ENTRY for row in rows for button in row):
        rows.append([InlineKeyboardButton(text="🔻 Разряд BW600",
                                          callback_data=ENTRY)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def install_discharge_cc_preview(app: Any) -> None:
    if getattr(app, "_bw600_cc_preview_installed", False):
        return
    original = app._build_dashboard_keyboard

    def dashboard_with_discharge(*args, **kwargs):
        return add_discharge_button(original(*args, **kwargs))

    app._build_dashboard_keyboard = dashboard_with_discharge

    @app.router.callback_query(F.data == ENTRY)
    async def open_discharge(call: Any):
        if not await app._check_chat_and_respond(call):
            return
        await call.answer()
        await call.message.answer(
            "<b>🔻 Разряд BW600</b>\n"
            "Одна общая система АКБ, четыре CC-конфигурации.\n"
            "Режим предварительного просмотра, физический START отключён.\n"
            "Ручной запуск и настройки на панели BW600 остаются независимыми; "
            "бот не перехватывает ручной RUN.\n"
            "BW600 можно использовать как пассивный измеритель одной банки "
            "во время заряда АКБ: бот не отправляет START, STOP или SET.",
            parse_mode="HTML", reply_markup=discharge_menu(),
        )

    @app.router.callback_query(F.data == "bwcc:cell")
    async def open_cell_modes(call: Any):
        if not await app._check_chat_and_respond(call):
            return
        await call.answer()
        await call.message.answer(
            "🔬 Разряд одной банки", reply_markup=discharge_cell_menu(),
        )

    @app.router.callback_query(F.data.startswith(MODE_PREFIX))
    async def preview_mode(call: Any):
        if not await app._check_chat_and_respond(call):
            return
        try:
            scope_s, kind_s = (call.data or "")[len(MODE_PREFIX):].split(":")
            scope, kind = Scope(scope_s), ProfileKind(kind_s)
            record = selected_battery_for_user(call.from_user.id)
            if record is not None and kind is ProfileKind.CUSTOM:
                wizard = getattr(app, "_bw600_cc_wizard", None)
                if wizard is not None:
                    view = wizard.begin(call.from_user.id,
                                        record.identity.battery_id, scope)
                else:
                    view = _preview(record, scope, kind)
            else:
                from runtime.discharge.cc_registry import get_reviewed_cc_profile
                source = (await get_reviewed_cc_profile(record.identity.battery_id)
                          if record is not None else None)
                view = _preview(record, scope, kind, reviewed_source=source)
        except (ValueError, KeyError, TypeError, AttributeError):
            await call.answer("Параметры АКБ требуют уточнения", show_alert=True)
            return
        await call.answer()
        await call.message.answer(
            view, parse_mode="HTML",
            reply_markup=discharge_cell_menu() if scope is Scope.CELL
            else discharge_menu(),
        )

    app._bw600_cc_preview_installed = True
