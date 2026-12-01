"""Read-only copyable evidence worksheet for an existing registered battery.

No measurement, profile or research threshold can be inferred from a battery
ID or an old charge cycle. The operator must supply every scientific field.
"""
from __future__ import annotations

_FIELDS = (
    ("Показатель", "ёмкость / пусковое напряжение / резерв"),
    ("Метод", "..."),
    ("Подготовка", "..."),
    ("Значение до", "..."),
    ("Погрешность до", "..."),
    ("Дата до", "..."),
    ("Температура до", "..."),
    ("Источник до", "..."),
    ("Протокол до", "да / нет"),
    ("Заряд до", "..."),
    ("Отдых до", "..."),
    ("Завершение подготовки до", "..."),
    ("Значение после", "..."),
    ("Погрешность после", "..."),
    ("Дата после", "..."),
    ("Температура после", "..."),
    ("Источник после", "..."),
    ("Протокол после", "да / нет"),
    ("Заряд после", "..."),
    ("Отдых после", "..."),
    ("Завершение подготовки после", "..."),
    ("Завершение обслуживания", "..."),
    ("Источник обслуживания", "..."),
    ("Минимальный прирост", "..."),
    ("Порог пригодности", "-"),
    ("Допуск температуры", "..."),
    ("Основание оценки", "..."),
)


def render_registered_pair_worksheet(battery_id: str) -> str:
    """Return a paste-ready one-message worksheet with only the verified ID.

    All other fields deliberately remain incomplete. Dates, tests, margins,
    method and physiological/electrochemical conclusions are never invented.
    """
    if (not isinstance(battery_id, str) or not battery_id.strip()
            or len(battery_id) > 120 or any(c in battery_id for c in ("\r", "\n", "|", ":"))):
        raise ValueError("functional_pair_template_battery_id_invalid")
    lines = ["/battery_pair", "АКБ: " + battery_id.strip()]
    lines.extend(f"{name}: {hint}" for name, hint in _FIELDS)
    return (
        "Бланк для зарегистрированной АКБ. Скопируйте строки начиная с /battery_pair, "
        "впишите реальные результаты и отправьте целиком. "
        "Многоточия и варианты через / не являются измерениями; "
        "все числовые пороги задаются по выбранной методике.\n\n"
        + "\n".join(lines)
    )


__all__ = ["render_registered_pair_worksheet"]
