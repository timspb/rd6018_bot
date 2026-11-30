"""Pure HTML rendering for an independent, non-actuating battery assessment."""
from __future__ import annotations

from html import escape

from runtime.charge.evidence.service_assessment import ServiceAssessment, ServiceStrategy

_LABELS = {
    ServiceStrategy.USE: "Эксплуатация без вмешательства; START не требуется",
    ServiceStrategy.OBSERVE: "Наблюдение / уточнение исходных данных",
    ServiceStrategy.ORDINARY_CHARGE: "Обычный заряд по штатной программе",
    ServiceStrategy.DIAGNOSTIC: "Дополнительная обоснованная диагностика",
    ServiceStrategy.RECOVERY_REVIEW: "Рассмотрение ограниченного восстановления",
    ServiceStrategy.STOP: "Прекратить обслуживание: независимое сообщение об опасности",
}


def render_initial_service_summary(result: ServiceAssessment) -> str:
    return escape(_LABELS[result.strategy])


def render_initial_service_assessment(battery_id: str, result: ServiceAssessment) -> str:
    observation = result.observation
    def value(number: float | None, suffix: str) -> str:
        return "UNKNOWN" if number is None else f"{number:.2f} {suffix}"
    lines = [
        f"<b>Первичная оценка АКБ: {escape(battery_id)}</b>",
        f"<b>Решение:</b> {escape(_LABELS[result.strategy])}",
        f"Доверие к оценке: {result.confidence.value}",
        "U / I / T: " + " / ".join((
            value(observation.voltage_v, "В"),
            value(observation.current_a, "А"),
            value(observation.temperature_c, "°C"),
        )),
        f"Измерения: {'актуальны' if observation.fresh else 'UNKNOWN / устарели'}",
        f"Источник: {escape(observation.source)}",
        f"Основания: {escape(', '.join(result.reasons))}",
    ]
    if result.function_reference:
        lines.append("Функциональная оценка: " + escape(result.function_reference))
    if result.comparison_reason:
        lines.append("Сравнимость функции до/после: " + escape(result.comparison_reason))
        lines.append("Эффект: " + escape(result.comparison_effect))
        if result.comparison_gain_interval is not None:
            lo, hi = result.comparison_gain_interval
            lines.append(f"Интервал изменения: [{lo:.3f}; {hi:.3f}] (единицы протокола)")
        lines.append("Изменение функции не доказывает удаление PbSO4 и не разрешает START.")
    if result.post_service_next_action:
        # Human-readable service recommendation derived only from a reviewed
        # matched functional pair; it never becomes a START/HV permission.
        from runtime.ui.telegram.post_service_guidance import format_post_service_guidance
        lines.append("<b>После обслуживания:</b> "
                     + format_post_service_guidance(result.post_service_next_action))
    if result.charge_need_reference:
        lines.append("Основание потребности в заряде: " + escape(result.charge_need_reference))
    if result.history_reference:
        lines.append("История: " + escape(result.history_reference))
    if result.hypotheses:
        lines.append("Непроверенные признаки: " + escape(", ".join(result.hypotheses)))
    lines.append("Это решение о необходимости обслуживания до START; не измерение SOC/SOH/CCA.")
    return "\n".join(lines)
