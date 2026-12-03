"""Pure operator help presentation text."""

from __future__ import annotations


def render_help_body() -> str:
    from runtime.optional_modules import optional_ui_enabled
    ai_line = "• /ai — анализ зарядки\n" if optional_ui_enabled("ai") else ""
    service_lines = (
        "• /battery_assess — оценка выбранной АКБ по имеющимся данным\n"
        "• /battery_need да/нет/неизвестно — нужен ли обычный заряд\n"
        if optional_ui_enabled("service_assessment") else ""
    )
    return (
        "• /start — главная панель\n"
        "• /modes — программы заряда\n"
        "• /programs — библиотека программ выбранной АКБ\n"
        "• /program — выполнение и результаты выбранной АКБ\n"
        "• /off — автоотключение\n"
        "• /logs — журнал событий\n"
        "• /stats — статистика\n"
        "• /entities — диагностика\n"
        "• /recovery_review — оценка АКБ для восстановления\n"
        f"{ai_line}"
        f"{service_lines}"
        "• /help — справка\n"
        "⚠️ Перед высоковольтным этапом отключите АКБ от бортсети автомобиля."
    )


__all__ = ["render_help_body"]
