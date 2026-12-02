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
    "CHARGE_NEED_REVIEW_REQUIRED": "Целесообразность заряда ещё требует проверки",
    "CHARGE_NOT_INDICATED": "По диагностике вмешательство не требуется",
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
        "capacity": ("Можно посмотреть ранее проверенные измерения Qout. "
                     "Подготовительный заряд RD6018 проходит отдельный штатный "
                     "мастер; сам по себе он НЕ подтверждает полный модельный "
                     "заряд, REST или возможность разряда BW600."),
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


def format_relaxation_summary(summary) -> str:
    """Plain observed voltage decay, never model-specific qualified REST."""
    from application.service_relaxation_query import LatestRelaxationSummary
    if summary is None:
        return ("<b>Диагностический отдых</b>\n"
                "В журнале выбранной АКБ пока нет наблюдений после OFF.\n"
                "Это не подтверждает и не опровергает полный заряд.")
    if not isinstance(summary, LatestRelaxationSummary):
        raise ValueError("typed_relaxation_summary_required")
    spans = []
    for label, measured in (
        ("5–15 мин",summary.early_slope_mv_min),
        ("15–60 мин",summary.late_slope_mv_min),
    ):
        spans.append(
            f"{label}: {measured:+.3f} мВ/мин" if measured is not None
            else f"{label}: недостаточно измерений")
    return (
        f"<b>Наблюдения после OFF</b> · {escape(summary.battery_id)}\n"
        f"Профиль: {escape(summary.profile)}; "
        f"точек: {summary.sample_count}; "
        f"наблюдалось: {summary.observed_span_s/60:.1f} мин\n"
        + "\n".join(spans) + "\n"
        "Это пассивные наблюдения напряжения в SAFE_WAIT, "
        "а не подтверждение непрерывной изоляции, полного заряда, "
        "сопоставимого отдыха для CAPACITY или стратификации."
    )


def format_charge_cycle_history(battery_id: str, cycles) -> str:
    """Render the already persisted battery-specific charge-cycle journal.

    Historic Ah-in is delivered charge, not measured Qout, capacity, full
    charge or validated model FINISH. Never infer activity from an open row.
    """
    from datetime import datetime, timezone
    from math import isfinite
    from battery_registry import RecoveryCycleEvidence

    if not isinstance(battery_id,str) or not battery_id.strip():
        raise ValueError("selected_battery_required")
    if not isinstance(cycles,(list,tuple)):
        raise ValueError("existing_cycle_history_required")
    rows=list(reversed(cycles[-3:]))
    if any(not isinstance(c,RecoveryCycleEvidence) or
           c.battery_id!=battery_id for c in rows):
        raise ValueError("cycle_history_cross_battery_or_invalid")
    title=f"<b>Журнал зарядных сессий</b> · {escape(battery_id)}"
    if not rows:
        return (title+"\nВ журнале этой АКБ пока нет зарядных циклов."
                "\nОтсутствие записи не является диагностикой состояния АКБ.")
    lines=[title]
    for cycle in rows:
        start=cycle.started_at
        if type(start) not in (int,float) or not isfinite(start) or start<=0:
            raise ValueError("cycle_timestamp_invalid")
        when=datetime.fromtimestamp(start,timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
        state=("завершена запись" if cycle.completed_at is not None
               else "нет подтверждения завершения в журнале")
        lines.append(
            f"<b>{escape(cycle.intent.value)}</b> · {when} · {state}")
        fields=[]
        for key,value,unit in (
            ("Уставка MAIN",cycle.main_target_v,"В"),
            ("Заряд, вход",cycle.main_ah_in,"А·ч"),
            ("Максимальная T",cycle.temp_max_c,"°C"),
        ):
            if type(value) in (int,float) and isfinite(value):
                fields.append(f"{key}: {value:.2f} {unit}")
        if fields:
            lines.append("; ".join(fields))
        if cycle.outcome:
            lines.append("Итог в журнале: "+escape(cycle.outcome[:100]))
    lines.append(
        "Записи истории не подтверждают полный модельный заряд, независимый "
        "REST, ёмкость, SOC, безопасность или эффективность восстановления."
    )
    return "\n".join(lines)


def format_charge_trace_history(battery_id: str, rows) -> str:
    """Render actual U/I/T samples, not a fictional recovered charge session."""
    from datetime import datetime, timezone
    from math import isfinite
    if not isinstance(battery_id,str) or not battery_id.strip():
        raise ValueError("selected_battery_required")
    if not isinstance(rows,(list,tuple)):
        raise ValueError("typed_trace_history_required")
    title=f"<b>Наблюдения зарядных сессий</b> · {escape(battery_id)}"
    if not rows:
        return (title+"\nНет записей зарядных сессий для выбранной АКБ."
                "\nОтсутствие записи не подтверждает состояние АКБ.")
    lines=[title]
    for item in rows[:3]:
        if (not isinstance(item,dict)
                or item.get("battery_id")!=battery_id):
            raise ValueError("trace_cross_battery_or_invalid")
        when=item.get("last_observed_at_s")
        if type(when) not in (int,float) or not isfinite(when):
            raise ValueError("trace_last_sample_timestamp_invalid")
        try:
            label=datetime.fromtimestamp(when,timezone.utc).strftime(
                "%d.%m.%Y %H:%M UTC")
        except (OverflowError,OSError,ValueError):
            label="время недоступно"
        count=item.get("sample_count")
        if type(count) is not int or count<1:
            raise ValueError("trace_sample_count_invalid")
        stage=escape(str(item.get("last_stage") or "UNKNOWN")[:85])
        lines.append(
            f"<b>{label}</b> · {count} точек · последний этап: {stage}")
        details=[]
        for key,field,unit in (
            ("U","last_voltage_v","В"),
            ("I","last_current_a","А"),
            ("T","last_temp_c","°C"),
            ("Uset","last_target_voltage_v","В"),
        ):
            value=item.get(field)
            if type(value) in (float,int) and isfinite(value):
                details.append(f"{key}: {value:.2f} {unit}")
        if details:
            lines.append("Последний образец: "+"; ".join(details))
        cv_points=item.get("cv_reported_on_sample_count")
        if type(cv_points) is int and 0 <= cv_points <= count:
            lines.append(
                f"Архивных точек с признаком CV и Output ON: {cv_points}. "
                "Это не независимая квалификация Native CV."
            )
        peak_temp=item.get("max_observed_temp_c")
        if type(peak_temp) in (float,int) and isfinite(peak_temp):
            lines.append(f"Максимальная зарегистрированная T: {peak_temp:.1f} °C")
        if item.get("last_output_on") is True:
            lines.append("В последнем образце Output был ON; это НЕ текущее состояние.")
    lines.append(
        "Исторические U/I/T не подтверждают завершение MAIN/FINISH, "
        "физический OFF сейчас, полный заряд, REST, Qout или SOC."
    )
    return "\n".join(lines)


__all__ = ["format_service_program_preview","format_relaxation_summary","format_charge_cycle_history","format_charge_trace_history"]
