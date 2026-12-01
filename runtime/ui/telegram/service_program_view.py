"""Compact operator presentation of the existing D18 service preview.

Only labels and flow hints. Never modifies program semantics or grants START.
"""
from __future__ import annotations

from html import escape

from application.service_program_preview import (
    GOAL_LABELS, ServiceProgramPreview,
)
from runtime.charge.evidence.service_assessment import ServiceAssessment

_STEP = {
    "INITIAL_DIAGNOSTICS": "Первичная диагностика",
    "CHARGE_REVIEW": "Заряд по проверенному профилю",
    "TREATMENT_REVIEW": "Выбор восстановительного воздействия по диагностике",
    "TREATMENT_COMPLETION": "Подтверждение фактического результата воздействия",
    "MODEL_FULL_CHARGE": "Подготовительный полный заряд",
    "POST_CHARGE_REST": "Диагностический отдых",
    "OPTIONAL_REVIEWED_CC_CAPACITY": "Контрольная разрядная сессия CC",
    "FINAL_CHARGE_OR_RETIREMENT": "Завершающий заряд либо вывод из эксплуатации",
}
_STATUS = {
    "SAFETY_REVIEW": "Необходима проверка безопасности",
    "DIAGNOSTICS": "Можно изучить имеющуюся диагностику",
    "PHYSICAL_BW_METHOD_HOLD": "Разрядное оборудование ещё не допущено",
    "CHARGE_NEED_REVIEW_REQUIRED": "Не установлена необходимость заряда",
    "RECOVERY_METHOD_REVIEW_REQUIRED": "Нет подтверждённой методики восстановления",
    "METHOD_REVIEW_REQUIRED": "Методика подлежит проверке перед запуском",
}
_STRATEGY = {
    "USE": "Эксплуатация без обслуживания",
    "OBSERVE": "Нужны дополнительные наблюдения",
    "ORDINARY_CHARGE": "Показан обычный заряд",
    "DIAGNOSTIC": "Диагностика",
    "RECOVERY_REVIEW": "Восстановление требует проверки",
    "STOP": "Остановить обслуживание и проверить АКБ",
}


def format_service_program_preview(
    preview: ServiceProgramPreview, assessment: ServiceAssessment
) -> str:
    if (not isinstance(preview, ServiceProgramPreview)
            or not isinstance(assessment, ServiceAssessment)):
        raise ValueError("typed_service_program_and_assessment_required")
    steps = " → ".join(_STEP.get(step, step.replace("_", " ").capitalize())
                      for step in preview.stage_names)
    status = _STATUS.get(preview.status, "Нужно уточнить программу")
    strategy = _STRATEGY.get(assessment.strategy.value, "Решение не установлено")
    recipe = (
        f"Рецепт RD6018: <code>{escape(preview.recipe_id)}</code>\n"
        if preview.recipe_id else ""
    )
    guidance = {
        "normal": "Для проверки допуска используйте штатный мастер заряда.",
        "recovery": "Выбранная цель не означает, что восстановление уже показано.",
        "conditioning": "Подготовка метода и результат воздействия проверяются отдельно.",
        "capacity": "Можно посмотреть ранее проверенные измерения Qout.",
        "diagnostic": "Можно открыть измерения и историю этой АКБ.",
    }[preview.goal]
    return (
        f"<b>{escape(GOAL_LABELS[preview.goal])}</b> · "
        f"{escape(preview.battery_id)}\n"
        f"По данным диагностики: {escape(strategy)}\n"
        f"Состояние программы: {escape(status)}\n"
        f"Последовательность: {escape(steps)}\n"
        f"{recipe}"
        f"{escape(guidance)}\n"
        "Выбор программы не запускает оборудование."
    )


__all__ = ["format_service_program_preview"]
