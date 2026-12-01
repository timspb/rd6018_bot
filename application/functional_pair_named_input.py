"""Readable Telegram worksheet for matched functional tests (no JSON/pipe syntax).

No FSM, session cache, scheduler or additional registry writer. Reuses the
canonical strict parser and existing atomic review writer.
"""
from __future__ import annotations

from application.functional_pair_input import parse_functional_pair_input

_METRICS = {
    "ёмкость": "available_capacity_ah",
    "емкость": "available_capacity_ah",
    "пусковое напряжение": "matched_start_load_voltage_v",
    "резерв": "reserve_duration_s",
}

_FIELDS = (
    "АКБ", "Показатель", "Метод", "Подготовка",
    "Значение до", "Погрешность до", "Дата до", "Температура до",
    "Источник до", "Протокол до",
    "Заряд до", "Отдых до", "Завершение подготовки до",
    "Значение после", "Погрешность после", "Дата после",
    "Температура после", "Источник после", "Протокол после",
    "Заряд после", "Отдых после", "Завершение подготовки после",
    "Завершение обслуживания", "Источник обслуживания",
    "Минимальный прирост", "Порог пригодности", "Допуск температуры",
    "Основание оценки",
)

_CAPACITY_FIELDS = frozenset(
    f"{field} {when}"
    for when in ("до", "после")
    for field in ("Заряд", "Отдых", "Завершение подготовки")
)

WORKSHEET_HELP = (
    "Заполните бланк и отправьте одним сообщением. Это только запись "
    "независимых измерений, не команда заряднику.\n"
    "/battery_pair\n"
    "АКБ: (выберите зарегистрированную АКБ)\n"
    "Показатель: ёмкость / пусковое напряжение / резерв\n"
    "Метод: (ссылка на применённый протокол испытания)\n"
    "Подготовка: (одинаковый протокол подготовки)\n"
    "Значение до: ...\nПогрешность до: ...\n"
    "Дата до: 2026-11-20T12:00:00Z\nТемпература до: ...\n"
    "Источник до: ...\nПротокол до: да / нет\n"
    "Заряд до: (ссылка на подтверждённый полный заряд)\n"
    "Отдых до: (ссылка на подтверждённый отдых)\n"
    "Завершение подготовки до: (ISO8601 с часовым поясом)\n"
    "Значение после: ...\nПогрешность после: ...\n"
    "Дата после: 2026-11-25T12:00:00Z\nТемпература после: ...\n"
    "Источник после: ...\nПротокол после: да / нет\n"
    "Заряд после: (независимое свидетельство заряда)\n"
    "Отдых после: (независимое свидетельство отдыха)\n"
    "Завершение подготовки после: (ISO8601 с часовым поясом)\n"
    "Завершение обслуживания: 2026-11-22T12:00:00Z\n"
    "Источник обслуживания: ...\n"
    "Минимальный прирост: (критерий выбранного протокола)\n"
    "Порог пригодности: ... / - (если не установлен)\n"
    "Допуск температуры: (условие сопоставимости протокола)\n"
    "Основание оценки: (ссылка на экспертную проверку)\n"
    "Не заполняйте неизвестные научные пороги произвольными цифрами. "
    "Без достоверных границ и ссылок запись не принимается."
)


def parse_named_functional_pair(text: str, *, now_s: float):
    if not isinstance(text, str) or len(text) > 3400:
        raise ValueError("functional_pair_input_length_invalid")
    pairs = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        key, sep, value = line.partition(":")
        key = key.strip()
        if not sep or key not in _FIELDS:
            raise ValueError("functional_pair_unknown_field:" + key)
        if key in pairs:
            raise ValueError("functional_pair_duplicate_field:" + key)
        value = value.strip()
        # A copyable blank worksheet is NOT an operator measurement.
        # Capacity-only fields can remain blank for other functional metrics.
        if key in _CAPACITY_FIELDS and value in {"", "...", "\u2026"}:
            continue
        if (not value or value in {"...", "\u2026"}
                or any(char in value for char in ("|", "\r", "\n", ","))):
            raise ValueError("functional_pair_field_invalid:" + key)
        pairs[key] = value
    metric = _METRICS.get(pairs.get("Показатель", "").lower())
    if metric is None:
        raise ValueError("functional_pair_metric_unknown")
    required = set(_FIELDS)
    if metric != "available_capacity_ah":
        required -= _CAPACITY_FIELDS
    missing = required - set(pairs)
    if missing:
        raise ValueError("functional_pair_missing_fields:" + ", ".join(sorted(missing)))

    def proof(key):
        flag = pairs[key].lower()
        if flag not in {"да", "нет"}:
            raise ValueError("functional_pair_proof_requires_yes_no:" + key)
        return "yes" if flag == "да" else "no"

    def sample(suffix):
        values = (
            pairs["Значение " + suffix], pairs["Погрешность " + suffix],
            pairs["Дата " + suffix], pairs["Температура " + suffix],
            pairs["Источник " + suffix], proof("Протокол " + suffix),
        )
        if metric == "available_capacity_ah":
            values += (
                pairs["Заряд " + suffix], pairs["Отдых " + suffix],
                pairs["Завершение подготовки " + suffix],
            )
        return ",".join(values)

    canonical = " | ".join((
        pairs["АКБ"], metric, pairs["Метод"], pairs["Подготовка"],
        sample("до"), sample("после"),
        ",".join((pairs["Завершение обслуживания"], pairs["Источник обслуживания"])),
        pairs["Минимальный прирост"], pairs["Порог пригодности"],
        pairs["Допуск температуры"], pairs["Основание оценки"],
    ))
    return parse_functional_pair_input(canonical, now_s=now_s)


__all__ = ["WORKSHEET_HELP", "parse_named_functional_pair"]
