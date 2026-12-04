"""Telegram D01 measured values and evidence boundary; never SOC or SOH."""
from __future__ import annotations

from datetime import datetime,timezone
from html import escape

from application.passive_rd_d01 import OperatorD01Result


def format_passive_rd_d01(result:OperatorD01Result)->str:
    if not isinstance(result,OperatorD01Result):
        raise ValueError("typed D01 outcome required")
    title=f"🔎 <b>D01 · пассивная диагностика {escape(result.battery_id)}</b>"
    if result.sample is None:
        reasons={
            "BATTERY_NOT_REGISTERED":"АКБ отсутствует в реестре.",
            "NO_SELECTED_BATTERY":"Сначала выберите АКБ.",
            "NATIVE_OFF_OR_FRESH_U_I_T_UNQUALIFIED":(
                "Нет одновременных свежих Native U/I/T с R18=OFF "
                "того же поколения. Выход может работать либо источник "
                "телеметрии не подтверждён."),
        }
        return (
            title+"\n"+reasons.get(result.status,"Измерение не подтверждено.")+
            "\nЗапись не создана. Никаких команд оборудованию не отправлено.")
    s=result.sample
    at=datetime.fromtimestamp(s.measured_at_s,timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC")
    lines=[
        title,
        f"Наблюдение #{result.source_record_id} · {at}",
        f"U АКБ: <b>{s.voltage_v:.3f} В</b> "
        f"· ток RD: {s.current_a:+.3f} А",
        f"Внешний датчик T: {s.external_temp_c:.1f} °C",
        "Источник: свежий ESP Native, R18=OFF, "
        f"поколение {escape(s.native_epoch)}.",
    ]
    if result.status=="REUSED_NATIVE_SAMPLE":
        lines.append(
            "Повторно прочитан уже сохранённый аппаратный Native-отсчёт. "
            "Новая точка не создана; ΔU и интервал от нажатий "
            "не рассчитываются.")
        return "\n".join(lines)
    comparison=result.comparison
    if comparison is None or comparison.status=="BASELINE_ONLY":
        lines.append(
            "Первая запись. Следующее измерение D01 позволит "
            "показать фактическое изменение U и T.")
    elif comparison.status=="MEASURED_RD_OFF_DELTA_ONLY":
        hours=float(comparison.elapsed_s)/3600.
        delta_temp=(
            f"{comparison.delta_temp_c:+.1f} °C"
            if comparison.delta_temp_c is not None
            else "UNKNOWN (нового T-отсчёта нет)")
        lines.append(
            f"Два аппаратных отсчёта: ΔU {comparison.delta_v:+.3f} В, "
            f"ΔT {delta_temp} "
            f"за {hours:.2f} ч по Native source timestamps.")
    elif comparison.status=="REGISTERED_IDENTITY_CHANGED":
        lines.append(
            "Данные прежней регистрации АКБ сохранены, "
            "но с новой идентичностью не сравниваются.")
    else:
        lines.append(
            "История сохранена, но динамика UNKNOWN: исходные отсчёты "
            "не сравнимы по Native epoch/source, перезапуску или часам.")
    reviews={
        "DOCUMENTED_DANGEROUS_DEFECT":
            "Независимая запись: опасный дефект. "
            "Дальнейшее обслуживание требует отдельного решения Safety.",
        "DOCUMENTED_ORDINARY_CHARGE_NEEDED":
            "Независимая запись: требуется штатный заряд; "
            "D01 его не запускает.",
        "FUNCTION_ADEQUATE_BY_SEPARATE_REVIEW":
            "Независимая запись: функция признана достаточной; "
            "D01 это не измеряет.",
    }
    if result.independent_review in reviews:
        lines.append(reviews[result.independent_review])
    lines.extend([
        "RD Output OFF не доказывает отсутствия внешней нагрузки "
        "или завершения релаксации.",
        "Это измеренная динамика клеммного U, не оценка SOC, "
        "C20, саморазряда или успешности восстановления. "
        "АКБ связывается с записью по выбору оператора, "
        "а не по физическому идентификатору.",
        "Повторить измерение можно этой же кнопкой; "
        "START и параметры БП не изменены.",
    ])
    return "\n".join(lines)




def format_d01_d18_followup(result)->str:
    """One compact appended decision, not a second dashboard or START."""
    from application.d01_d18_action_projection import D01D18NextAction
    if not isinstance(result,D01D18NextAction):
        raise ValueError("typed existing D18 action required")
    labels={
        "STOP_SAFETY":"STOP_SAFETY",
        "USE_OR_MONITOR":"Завершить обслуживание / эксплуатация",
        "NORMAL_PROFILE":"Штатный заряд",
        "REVIEWED_RECOVERY":"Рассмотреть принятую R02",
        "REVIEWED_RECOVERY_OPTIONS":"Выбрать обоснованную R02",
        "REVIEW_PREVIOUS_METHOD":"Пересмотреть предыдущий метод",
        "ASSESS_OPERATIONAL_FITNESS":"Завершить восстановление, проверить пригодность",
        "REPEAT_COMPARABLE_FUNCTION":"Уточнить сопоставимость функции",
        "REVIEW_EFFECT_UNCERTAINTY":"Оценить неопределённость эффекта",
        "REVIEW_ALTERNATE_METHOD":"Рассмотреть иной обоснованный метод",
        "CONFIRM_USEFUL_FUNCTION":"Подтвердить эксплуатационную функцию",
        "RECOVERY_REVIEW_NO_METHOD":"Пересмотр метода без воздействия",
        "TARGETED_RETENTION_OBSERVATION":"Целевое пассивное наблюдение",
        "SG_VERIFICATION":"Подтвердить межбаночный разбаланс",
        "CHECK_CHARGE_NEED":"Уточнить необходимость заряда",
        "MEASURE_USEFUL_FUNCTION":"Проверить полезную функцию",
    }
    text=[
        "<b>D18 · следующий обоснованный шаг:</b> "+
            escape(labels.get(result.action,result.action)),
        "<b>Диагностический вопрос:</b> "+escape(result.question),
        escape(result.explanation),
    ]
    if result.evidence:
        known={
            "original_native_rd_d01_history_recorded":"Native D01",
            "battery_specific_gravity_history_recorded":"SG",
            "original_sg_cell_imbalance_requires_verification":"межбаночный SG",
            "original_dynamic_loop_probe_recorded_not_battery_R":"токовый отклик",
            "qualified_functional_pair_recorded":"сопоставимая функция",
            "completed_recovery_history_recorded":"история обслуживания",
            "service_to_d01_elapsed_calendar_time_only":"календарный интервал",
        }
        text.append(
            "Учтены прежние записи: "+
            escape(", ".join(known.get(k,k) for k in result.evidence)))
    text.append(
        "Внешняя нагрузка, фактический отстой, SOC и химический эффект "
        "не выводятся из R18=OFF. Это выбор следующего действия, "
        "не аппаратный допуск.")
    return "\n".join(text)

__all__=["format_passive_rd_d01","format_d01_d18_followup"]
