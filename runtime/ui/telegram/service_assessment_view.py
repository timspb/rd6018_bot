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


def render_capacity_pair_summary(review) -> str:
    """Existing battery card: actual registered Qout before/after, not a SOH claim.

    This is the same current append-only service review that the D18 pair
    writer commits. No new measurement source, thresholds or UI state.
    """
    from runtime.charge.evidence.functional_comparison import (
        FunctionalMetric, ReviewedFunctionalComparison,
        assess_functional_comparison,
    )
    if review is None or getattr(review,"current",False) is not True:
        return "No current reviewed capacity pair."
    pair=getattr(getattr(review,"evidence",None),"functional_comparison",None)
    if not isinstance(pair,ReviewedFunctionalComparison):
        return "No current reviewed capacity pair."
    result=assess_functional_comparison(pair)
    if (not result.comparable
            or pair.before.metric is not FunctionalMetric.AVAILABLE_CAPACITY_AH
            or pair.before.battery_id != review.identity.battery_id):
        return ("No comparable independently reviewed capacity pair. "
                "Older Qout records lacking independent complete-charge "
                "and postcharge REST evidence are NOT full-capacity "
                "baselines; unknown-SOC discharge is residual Ah only.")
    lines=[
        "<b>Measured available capacity (Qout), same discharge protocol</b>",
        f"Before: {pair.before.value:.3f} +/- {pair.before.uncertainty:.3f} Ah",
        f"After: {pair.after.value:.3f} +/- {pair.after.uncertainty:.3f} Ah",
        f"Possible gain interval: [{result.gain_lower:.3f}; "
        f"{result.gain_upper:.3f}] Ah",
        "Observed change: " + escape(result.functional.effect.value),
        "Functional adequacy: " + escape(result.functional.function.value),
        "Matched method: " + escape(pair.before.method_reference),
        "Preparation: " + escape(pair.before.preparation_protocol_reference),
    ]
    from runtime.charge.evidence.post_service_recommendation import recommend_after_service
    from runtime.ui.telegram.post_service_guidance import format_post_service_guidance
    recommendation=recommend_after_service(result)
    lines.append("<b>Next service decision:</b> " +
                 format_post_service_guidance(recommendation.next_action.value))
    danger=review.evidence.dangerous_defect
    if danger is True:
        lines.insert(1,"DANGEROUS DEFECT DOCUMENTED: charge and recovery are not authorised.")
    elif danger is None:
        lines.insert(1,"Dangerous-defect assessment: UNKNOWN; capacity gain is not safety clearance.")
    if review.evidence.ordinary_charge_needed is False:
        lines.append("Independent ordinary charge need: NOT ESTABLISHED (reviewed no-need).")
    if pair.required_usable_value is None:
        lines.append("Usable-capacity threshold: not independently reviewed")
    else:
        lines.append(f"Reviewed usable threshold: {pair.required_usable_value:.3f} Ah")
    lines.append("A Qout comparison is not C20/SOH/CCA unless independently "
                 "qualified; improvement is not chemical or causal proof. "
                 "This report does not authorize START or recovery.")
    return "\n".join(lines)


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
