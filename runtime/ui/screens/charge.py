"""Canonical charge-program selection screen."""

from __future__ import annotations

from runtime.ui.actions import UIAction
from runtime.ui.buttons import ButtonSpec
from runtime.ui.screen import ScreenId, ScreenSpec


def charge_button_spec() -> ButtonSpec:
    return ButtonSpec(
        button_id="charge.open",
        label="▶️ Новая программа",
        action=UIAction.OPEN_CHARGE,
        target_screen=ScreenId.CHARGE.value,
    )


def _profile(button_id: str, label: str, profile: str) -> ButtonSpec:
    return ButtonSpec(
        button_id=button_id,
        label=label,
        action=UIAction.SELECT_PROFILE,
        payload=(("profile", profile),),
    )


def build_charge_program_screen(*, manual_interrupted: bool = False) -> ScreenSpec:
    body = "Выберите тип аккумулятора или сохранённую АКБ."
    rows: list[tuple[ButtonSpec, ...]] = [
        (
            _profile("charge.profile.caca", "🟦 Ca/Ca", "Ca/Ca"),
            _profile("charge.profile.efb", "🟧 EFB", "EFB"),
            _profile("charge.profile.agm", "🟥 AGM", "AGM"),
        ),
        (
            ButtonSpec(
                button_id="charge.batteries",
                label="🔋 Мои АКБ",
                action=UIAction.OPEN_BATTERIES,
                target_screen=ScreenId.BATTERIES.value,
            ),
            ButtonSpec(
                button_id="charge.battery_add",
                label="➕ Добавить АКБ",
                action=UIAction.OPEN_BATTERY_ADD,
                target_screen=ScreenId.BATTERIES.value,
            ),
        ),
        (
            ButtonSpec(
                button_id="charge.manual",
                label="🛠 Ручной MAIN → MIX",
                action=UIAction.OPEN_MANUAL,
                target_screen=ScreenId.MANUAL.value,
            ),
            ButtonSpec(
                button_id="charge.off_conditions",
                label="⏹ Автоотключение",
                action=UIAction.OPEN_OFF_CONDITIONS,
                target_screen=ScreenId.OFF_CONDITIONS.value,
            ),
        ),
    ]
    if manual_interrupted:
        rows.append(
            (
                ButtonSpec(
                    button_id="charge.manual_interrupted",
                    label="↻ Прерванный заряд",
                    action=UIAction.OPEN_INTERRUPTED_MANUAL,
                    target_screen=ScreenId.MANUAL.value,
                ),
            )
        )
    rows.append(
        (
            ButtonSpec(
                button_id="charge.back_home",
                label="⬅ К панели",
                action=UIAction.OPEN_HOME,
                target_screen=ScreenId.HOME.value,
            ),
        )
    )
    return ScreenSpec(
        screen_id=ScreenId.CHARGE,
        title="🔋 Программа заряда",
        body=body,
        buttons=tuple(rows),
    )


__all__ = ["build_charge_program_screen", "charge_button_spec"]
