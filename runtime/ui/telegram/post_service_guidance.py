"""Readable D08 post-treatment recommendation in existing Telegram HMI."""
from __future__ import annotations

from html import escape
from runtime.charge.evidence.post_service_recommendation import ServiceNextAction

_GUIDANCE = {
    ServiceNextAction.REPEAT_MATCHED_MEASUREMENT:
        "Повторить измерение функции тем же методом и при сопоставимых условиях.",
    ServiceNextAction.STOP_METHOD_AND_REVIEW:
        "Прекратить проверяемый способ восстановления: функция после обработки ухудшилась.",
    ServiceNextAction.REVIEW_UNPRODUCTIVE_METHOD:
        "Полученный прирост недостаточен по выбранному критерию. Пересмотреть метод; не повторять его автоматически.",
    ServiceNextAction.ASSESS_OPERATIONAL_FITNESS:
        "Функция по выбранному критерию достаточна. Отдельно проверить безопасность и пригодность к эксплуатации.",
    ServiceNextAction.REVIEW_OTHER_METHOD:
        "Функция батареи пока недостаточна. Рассмотреть следующий метод только после оценки причин и допустимости.",
    ServiceNextAction.CONFIRM_USEFUL_FUNCTION:
        "Измеренный результат улучшился, но пригодность не установлена. Нужен независимый нагрузочный или иной функциональный критерий.",
    ServiceNextAction.COLLECT_COMPARABLE_EVIDENCE:
        "Итог обслуживания пока не установлен. Нужны дополнительные сопоставимые измерения.",
}


def format_post_service_guidance(action: str) -> str:
    """Display advice, not implementation IDs or an execution button."""
    try:
        return escape(_GUIDANCE[ServiceNextAction(action)])
    except (ValueError, TypeError, KeyError):
        return "Результат обслуживания требует повторной оценки."


__all__ = ["format_post_service_guidance"]
