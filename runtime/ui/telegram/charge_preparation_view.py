"""Operator-facing exact-model charge readiness, with no safety authority."""
from __future__ import annotations

from html import escape

from application.service_charge_preparation_status import ChargePreparationStatus

_ACTION = {
    "NO_SESSION": "Нет сохранённой зарядной сессии для оценки подготовки.",
    "NO_MATCHED_SESSION": "Текущая сессия принадлежит другой АКБ. Данные не переносим.",
    "MAIN_NOT_REVIEWABLY_FINISHED": "Нет подтверждённого завершения NORMAL MAIN для выбранной АКБ.",
    "PROFILE_BATTERY_MISMATCH": "Профиль заряда не соответствует химии выбранной АКБ.",
    "OFF_WITNESS_MISSING": "Сохранён только запрос OFF, независимое подтверждение не записано.",
    "OFF_WITNESS_INVALID": "Подтверждение OFF не совпадает с сессией и АКБ.",
    "MODEL_REVIEW_MISSING": "Нет актуальной модельной методики, проверенной до начала этой сессии.",
    "RECIPE_BINDING_INVALID": "Не подтверждена идентичность использованного рецепта.",
    "RECIPE_REVIEW_MISMATCH": "Методика не соответствует рецепту этой сессии.",
    "MODEL_METHOD_UNESTABLISHED": "Требования производителя к завершению заряда не установлены.",
    "SEPARATE_FINISH_NOT_OBSERVED": (
        "Производитель требует отдельную FINISH. Её исполнение пока не подтверждено."
    ),
    "MODEL_MAIN_ONLY_REQUIRES_INDEPENDENT_ACCEPTANCE": (
        "Производитель допускает MAIN_ONLY, но соответствие полного заряда "
        "и завершение обязательных проверок ещё не приняты независимо."
    ),
}


def render_charge_preparation_status(value: ChargePreparationStatus) -> str:
    if not isinstance(value, ChargePreparationStatus):
        raise ValueError("charge_preparation_status_required")
    main = _ACTION.get(value.status, "Методика подготовки требует независимой проверки.")
    lines = [
        f"<b>Подготовка к измерению ёмкости</b> · {escape(value.battery_id)}",
        escape(main),
        (
            "Историческое подтверждение Native OFF для этой NORMAL-сессии: есть."
            if value.terminal_off_historically_witnessed
            else "Историческое подтверждение Native OFF: отсутствует или неприменимо."
        ),
    ]
    if value.model_method_reference:
        lines.append("Источник методики: " + escape(value.model_method_reference))
    if value.manufacturer_finish_requirement:
        lines.append("Модельная FINISH: " + escape(value.manufacturer_finish_requirement))
    lines.extend((
        "Полный модельный заряд: НЕ КВАЛИФИЦИРОВАН.",
        "Независимый послезарядный REST: НЕ КВАЛИФИЦИРОВАН.",
        "Контрольный разряд BW600: НЕ РАЗРЕШЁН.",
        "Историческая запись OFF не подтверждает текущее физическое состояние выхода.",
        "Далее: сверить конкретный заводской метод, независимую FINISH (если "
        "требуется), фактические U/I/T, состояние электролита и завершение REST.",
    ))
    return "\n".join(lines)


__all__ = ["render_charge_preparation_status"]
