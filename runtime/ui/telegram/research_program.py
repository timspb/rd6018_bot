"""Compact read-only Telegram D34 operator status; never a START route."""
from __future__ import annotations

from html import escape

from aiogram.filters import Command

from application.research_program_read_model import (
    ResearchProgramStatus,original_research_status,
)


_OUTCOMES={
    "RECIPE_SEQUENCE_FINISHED":"Программа завершена",
    "STOP_AND_REVIEW":"Остановлено; требуется проверка",
    "RECONCILE_UNCERTAIN_ON":"Неопределённый Output ON: проверить аппаратно",
    "RECONCILE_UNCERTAIN_OFF":"Неопределённый Output OFF: проверить аппаратно",
    "RESTORED_INACTIVE_OR_RUNNING_UNVERIFIED":"Сохранённое состояние; актуальная физика не подтверждена",
    "NOT_FOUND":"Программа не обнаружена",
}
_OPS={
    "diagnostics":"Диагностика",
    "native":"Штатный заряд",
    "finish":"Модельный FINISH",
    "step":"Step-воздействие",
    "desulf":"DESULF",
    "mix":"MIX",
    "capacity":"Измерение ёмкости",
    "rest":"REST",
    "bw_discharge":"Разряд",
    "manual":"Измерение вручную",
    "analysis":"Анализ",
    "disposition":"Решение",
}


def format_research_program_status(view:ResearchProgramStatus|None)->str:
    if view is None:
        return "Составная программа для выбранной АКБ не найдена."
    lines=[
        "<b>🔋 Обслуживание АКБ</b>",
        f"{escape(view.program_id)} · v{view.version}",
        f"АКБ: {escape(view.battery_id)}",
        escape(_OUTCOMES.get(view.status,view.status)),
        "Этап: " + escape(
            (_OPS.get(view.current_operation,view.current_operation or "")+
             (" · "+view.current_stage if view.current_stage else ""))
            if view.current_stage else "все предусмотренные этапы завершены"),
        f"История: {view.total_completed} завершённых посещений",
    ]
    if view.last_events:
        lines.append("<b>Последние этапы</b>")
        lines.extend(
            f"• {escape(stage)} — {escape(outcome)}"
            for stage,outcome in view.last_events)
    if isinstance(view.post_normal_function,dict):
        assessment=view.post_normal_function
        outcome=assessment.get("outcome")
        load=assessment.get("load_test_evidence")
        if isinstance(load,dict):
            desc={
                "GOAL_REACHED":"Конечная CC-проба: проверенная эксплуатационная нагрузка выдержана.",
                "NO_EFFECT":"Конечная CC-проба: конкретный проверенный критерий нагрузки не выполнен.",
                "COMPLETED":"Конечная CC-проба: функция по указанному критерию не установлена.",
            }.get(outcome)
        else:
            desc={
                "GOAL_REACHED":"После штатного заряда функция подтверждена; восстановительное воздействие пропущено.",
                "NO_EFFECT":"После штатного заряда подтверждена недостаточная функция; маршрут к предусмотренному восстановлению.",
                "COMPLETED":"Недостаточно актуальных независимых данных о функции; восстановление не назначено автоматически.",
            }.get(outcome)
        if desc:
            lines.append("<b>Решение после штатного заряда</b>")
            lines.append(escape(desc))
            if isinstance(load,dict):
                voltage=load.get("observed_terminal_voltage_v")
                if type(voltage) in (int,float):
                    lines.append(f"Измеренный U под нагрузкой: {voltage:.2f} В.")
                lines.append(
                    "Короткая проба не измеряет C20/CCA и не подтверждает "
                    "готовность к эксплуатации после отбора заряда.")
            lines.append("Заключение не устанавливает химическую причину.")
    if view.completed_physical_treatments:
        summary={}
        for kind,_,_ in view.completed_physical_treatments:
            summary[kind]=summary.get(kind,0)+1
        lines.append("Завершённые воздействия (физический OFF): "+
                     ", ".join(f"{escape(kind)} ×{count}"
                               for kind,count in sorted(summary.items())))
    compared=view.capacity_pair
    if compared is not None:
        lines.append("<b>Сопоставление CAPACITY</b>")
        status=compared.get("status")
        if status=="COMPARABLE_REVIEWED":
            lines.append("Протоколы сопоставимы по независимой оценке")
            before=compared.get("first_observed_ah")
            after=compared.get("second_observed_ah")
            if all(type(x) in (float,int) for x in (before,after)):
                lines.append(f"Qout: {before:.2f} → {after:.2f} А·ч")
            assessment=compared.get("observed_change_assessment")
            if isinstance(assessment,dict):
                label={
                    "OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND":"Измеренный прирост выше оценённой погрешности и практического порога",
                    "OBSERVED_LOSS_EXCEEDS_REVIEWED_BAND":"Измеренное ухудшение выше установленного порога",
                    "OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND":"Изменение в пределах практической эквивалентности",
                    "OBSERVED_CHANGE_INDETERMINATE":"Значимость изменения не установлена",
                    "UNCERTAINTY_OR_CRITERIA_NOT_REVIEWED":"Погрешность/критерии не подтверждены",
                    "INTERVENTION_HISTORY_NOT_QUALIFIED":"История воздействий не квалифицирована",
                }.get(assessment.get("status"),"Значимость изменения не установлена")
                lines.append(label)
        else:
            lines.append("Сопоставимость не установлена; два Qout сохранены")
        lines.append("Эффект химического восстановления и причинность не доказаны")
    if getattr(view,"interrupted_load_warning",None)==(
            "D18_LOAD_INTERRUPTED_OFF_AND_SOC_UNVERIFIED"):
        lines.append(
            "Разряд остановлен или прерван. Фактически отданная "
            "доза и оставшийся заряд могут быть неизвестны. "
            "Без независимого подтверждения физического OFF "
            "запрещено автоматически начинать заряд.")
    if isinstance(view.service_disposition,dict):
        result=view.service_disposition
        actions={
            "REVIEW":"Требуется оценка текущей пригодности и доказательств",
            "STOP_METHOD_AND_REVIEW":"Не повторять этот метод; проверить ухудшение",
            "ASSESS_OPERATIONAL_FUNCTION":"Проверить функцию для конкретного применения",
            "REVIEW_UNPRODUCTIVE_METHOD":"Проверить результативность метода без нового цикла",
            "USE_FOR_REVIEWED_FUNCTION":"Независимо подтверждена функция для заявленного применения",
        }
        lines.append("<b>Итог обслуживания</b>")
        lines.append(escape(actions.get(
            result.get("recommended_next_action"),
            "Требуется отдельная оценка следующего действия")))
        if result.get("operational_function_supported") is True:
            lines.append(
                "Функциональная пригодность для проверенного применения: "
                "ПОДТВЕРЖДЕНА независимым обзором.")
            lines.append(
                "Это не подтверждает текущий Output OFF, SOC "
                "или химическую причину улучшения.")
        else:
            lines.append("Пригодность: НЕ УСТАНОВЛЕНА")
        if result.get("requires_model_recharge_before_return") is True:
            lines.append(
                "После фактического разряда повторный модельный заряд "
                "НЕ ПОДТВЕРЖДЁН. Не возвращать АКБ в эксплуатацию.")
        elif result.get("requires_independent_postload_charge_review") is True:
            lines.append(
                "После нагрузочного теста необходимость заряда требует "
                "независимой оценки. Не считать SOC подтверждённым.")
        elif result.get("model_charge_after_last_capacity_observed") is True:
            lines.append(
                "После CAPACITY выполнен модельный заряд, но SOC и "
                "эксплуатационная пригодность независимо не установлены.")
        elif result.get("postcapacity_return_state")==(
                "MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED"):
            lines.append(
                "После частичного разряда модельный заряд завершён, "
                "но полный SOC и эксплуатационная пригодность "
                "не подтверждены самим фактом заряда.")
        lines.append("Повторный START по этому отчёту не разрешён")
    lines.append("<i>Отчёт из журнала. Не подтверждает Output OFF сейчас и не разрешает START.</i>")
    return "\n".join(lines)


def inspect_operator_research_status(app,*,battery_id=None):
    from runtime.charge import persistence
    document=persistence.read_canonical_session(persistence.SESSION_FILE)
    if not isinstance(document,dict):
        return None
    session=document.get("v2_trace_session_id")
    if not isinstance(session,str) or not session:
        return None
    return original_research_status(document,session_id=session,battery_id=battery_id)


def install_research_program_status(app):
    """One user-facing command; same existing callback ACL, no new buttons."""
    # Composed only under the existing idempotent install_charge_program_screen
    # route. No new runtime namespace or installer ownership is created.
    @app.router.message(Command("program"))
    async def _program(message):
        if not await app._check_chat_and_respond(message):
            return
        from runtime.ui.telegram.battery_selection import selected_battery_for_user
        user=int(message.from_user.id if message.from_user else 0)
        chosen=selected_battery_for_user(user)
        if chosen is None:
            await message.answer(
                "Выберите сохранённую АКБ: команда /program показывает только её программу.",
                parse_mode=None)
            return
        try:
            view=inspect_operator_research_status(
                app,battery_id=chosen.identity.battery_id)
            output=format_research_program_status(view)
        except (ValueError,TypeError,OSError,KeyError):
            output=("Журнал составной программы повреждён либо не подтверждён. "
                    "Повторный START по этому сообщению запрещён.")
        await message.answer(output[:3850],parse_mode=app.ParseMode.HTML)

__all__=[
    "format_research_program_status",
    "inspect_operator_research_status","install_research_program_status",
]
