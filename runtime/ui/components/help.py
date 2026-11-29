"""Pure operator help presentation text."""

from __future__ import annotations


def render_help_body() -> str:
    from runtime.optional_modules import optional_ui_enabled
    ai_line = "• /ai — анализ зарядки\n" if optional_ui_enabled("ai") else ""
    return (
        "• /start — главная панель\n"
        "• /modes — программы заряда\n"
        "• /off — автоотключение\n"
        "• /logs — журнал событий\n"
        "• /stats — статистика\n"
        "• /entities — диагностика\n"
        "• /recovery_review — оценка АКБ для восстановления\n"
        f"{ai_line}"
        "• /help — справка\n"
        "⚠️ Перед высоковольтным этапом отключите АКБ от бортсети автомобиля."
    )


__all__ = ["render_help_body"]
