"""Canonical operator OFF-condition screen."""

from __future__ import annotations

from runtime.ui.actions import UIAction
from runtime.ui.buttons import ButtonSpec
from runtime.ui.screen import ScreenId, ScreenSpec


def off_conditions_button_spec() -> ButtonSpec:
    return ButtonSpec(
        button_id="off_conditions.open",
        label="⏹ Автоотключение",
        action=UIAction.OPEN_OFF_CONDITIONS,
        target_screen=ScreenId.OFF_CONDITIONS.value,
    )


def _preset(button_id: str, label: str, preset: str) -> ButtonSpec:
    return ButtonSpec(
        button_id=button_id,
        label=label,
        action=UIAction.SET_OFF_PRESET,
        payload=(("preset", preset),),
    )


def build_off_conditions_screen(status_line: str = "") -> ScreenSpec:
    status = str(status_line or "").strip()
    body = f"<b>Условие активно:</b> {status}\n" if status else "Условие не задано.\n"
    body += (
        "Выберите условие или введите команду:\n"
        "<code>off I&lt;=0.3</code> — ток ≤ 0,3 А\n"
        "<code>off I&gt;=2</code> — ток ≥ 2 А\n"
        "<code>off V&gt;=16.2</code> — напряжение ≥ 16,2 В\n"
        "<code>off V&lt;=13.2</code> — напряжение ≤ 13,2 В\n"
        "<code>off 2:00</code> — через 2 ч\n"
        "<code>off I&gt;=2 V&lt;=13.5 2:00</code> — несколько условий\n"
        "<code>off</code> — отменить условие\n"
        "Защиты могут отключить выход раньше."
    )
    back = ButtonSpec(
        button_id="off_conditions.back_home",
        label="⬅ К панели",
        action=UIAction.OPEN_HOME,
        target_screen=ScreenId.HOME.value,
    )
    return ScreenSpec(
        screen_id=ScreenId.OFF_CONDITIONS,
        title="⏹ Автоотключение",
        body=body,
        buttons=(
            (
                _preset("off_conditions.time_2h", "⏱ 2 часа", "time_2h"),
                _preset("off_conditions.i_le_030", "🔋 Ток ≤ 0,3 А", "i_le_030"),
            ),
            (
                _preset("off_conditions.v_ge_162", "⚡ Напряжение ≥ 16,2 В", "v_ge_162"),
                _preset("off_conditions.clear", "🧹 Отменить", "clear"),
            ),
            (back,),
        ),
    )


__all__ = ["build_off_conditions_screen", "off_conditions_button_spec"]
