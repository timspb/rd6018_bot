"""D34.36: practical NEXT ACTION projection of the ORIGINAL D18 decision.

Not a new battery diagnostic engine or executor. The actual strategy is
produced exclusively by load_initial_service_assessment/assess_initial_service;
this adapter selects a real existing Telegram programme/method/command and
asks a specific unanswered question where no method is currently admitted.
D01 voltage changes never become charge/recovery or safety permissions.
"""
from __future__ import annotations

from dataclasses import dataclass

from battery_registry import get_battery,latest_service_review
from battery_diagnostics_d01_store import latest_passive_rd_d01
from runtime.charge.evidence.service_assessment import (
    ServiceAssessment,ServiceObservation,ServiceStrategy,
)
from application.prestart_service_read_model import (
    load_initial_service_assessment,
)


@dataclass(frozen=True)
class D01D18NextAction:
    decision:ServiceAssessment
    action:str
    question:str
    explanation:str
    action_callback:str|None=None
    action_label:str|None=None
    evidence:tuple[str,...]=()
    has_stored_d01:bool=False
    method_options:tuple[tuple[str,str],...]=()


async def project_existing_d01_d18_action(
        *,app,battery_id:str,current_d01=None,
        registry=None)->D01D18NextAction:
    """No additional hardware read, and NEVER a physical START.

    Used by an on-demand D01 and by a history-only Telegram callback. All
    original human-reviewed facts must still be current for this exact
    registered battery. An old D01 sample is recorded context, not a fresh
    snapshot. Original D18 decides action; this supplies its next valid route.
    """
    if registry is None:
        import battery_registry as registry
    record=await registry.get_battery(battery_id)
    if record is None:
        raise KeyError("battery not registered")
    try:
        stored=await latest_passive_rd_d01(battery_id)
    except Exception:
        # Legacy fixture/site where optional D01 table has not been
        # initialized: already reviewed S01/R02, plain NORMAL and Safety
        # remain independently selectable without a D01 database ritual.
        stored=None
    # A caller's fresh sample is only current Native evidence from D01; an
    # already-stored sample is always marked historical/possibly stale.
    qualified=(current_d01 is not None
               and current_d01.battery_id==battery_id
               and current_d01.registry_snapshot==record.registry_snapshot
               and (not current_d01.battery_instance_id
                    or current_d01.battery_instance_id==record.instance_id))
    sample=current_d01 if qualified else stored
    if sample is not None and (
            (sample.battery_instance_id
             and sample.battery_instance_id!=record.instance_id)
            or (not sample.battery_instance_id
                and sample.registry_snapshot!=record.registry_snapshot)):
        sample=None
    observation=ServiceObservation(
        sample.voltage_v if sample is not None else None,
        sample.current_a if sample is not None else None,
        sample.external_temp_c if sample is not None else None,
        "qualified_native_rd_d01" if qualified else
        "stored_native_rd_d01" if sample is not None else
        "battery_registry_no_live_d01",
        "battery:d01:"+(sample.reading_identity or str(sample.source_stamp_s))
        if sample is not None else f"battery:{battery_id}",
        bool(qualified),
    )
    decision=await load_initial_service_assessment(
        battery=record.identity,observation=observation,registry=registry)
    history=tuple(x for x in decision.facts if x in (
        "original_native_rd_d01_history_recorded",
        "battery_specific_gravity_history_recorded",
        "original_sg_cell_imbalance_requires_verification",
        "original_dynamic_loop_probe_recorded_not_battery_R",
        "qualified_functional_pair_recorded",
        "completed_recovery_history_recorded",
        "service_to_d01_elapsed_calendar_time_only",
    ))
    base=dict(decision=decision,evidence=history,
              has_stored_d01=sample is not None)
    if decision.strategy is ServiceStrategy.STOP:
        return D01D18NextAction(**base,action="STOP_SAFETY",
            question="Есть ли независимое снятие подтверждённого опасного дефекта?",
            explanation=(
                "STOP_SAFETY: действующая независимая запись об опасности. "
                "Не предлагать заряд, DESULF, MIX, КТЦ или START. "
                "Повтор D01 не снимает установленный дефект."))
    if decision.strategy is ServiceStrategy.USE:
        return D01D18NextAction(**base,action="USE_OR_MONITOR",
            question="Остались ли эксплуатационные жалобы?",
            explanation=(
                "Независимо подтверждена достаточная функция и отсутствие "
                "потребности в штaтном заряде. Обслуживание можно завершить "
                "или наблюдать в эксплуатации; дополнительное воздействие "
                "не назначается."))
    if decision.strategy is ServiceStrategy.ORDINARY_CHARGE:
        from runtime.ui.telegram.charge import CHARGE_CALLBACK_DATA
        button=CHARGE_CALLBACK_DATA
        label="Выбрать штатный режим"
        catalog=getattr(app,"_user_recipe_catalog",None)
        if catalog is not None:
            from application.research_service_program_publisher import (
                publish_current_model_s01,
            )
            published=await publish_current_model_s01(catalog,battery_id)
            if published.program_id and published.version:
                from runtime.ui.telegram.research_program_catalog import (
                    program_selection_token,
                )
                button=("v2_research_pick_id:"+
                    program_selection_token(
                        published.program_id,published.version))
                label="Выбрать проверенную S01"
        return D01D18NextAction(**base,action="NORMAL_PROFILE",
            question="Какой модельный NORMAL/FINISH применим?",
            explanation=(
                "Независимо установлена потребность в штатном заряде. "
                "Выбрать исходный NORMAL или модельную S01 в существующем "
                "меню. Физическое разрешение и уставки проверяются "
                "исключительно при исходном START."),
            action_callback=button,action_label=label)
    # D34.37: the original D11/D18 outcome owner may supersede an earlier
    # recovery recommendation. A reviewed recipe is not evidence that the
    # preceding intervention worked or should be repeated.
    from runtime.charge.evidence.post_service_recommendation import ServiceNextAction
    prior=decision.post_service_next_action
    if prior and prior in (
            ServiceNextAction.STOP_METHOD_AND_REVIEW.value,
            ServiceNextAction.REVIEW_UNPRODUCTIVE_METHOD.value):
        return D01D18NextAction(**base,action="REVIEW_PREVIOUS_METHOD",
            question="Каков независимо обоснованный следующий метод после результата предыдущего?",
            explanation=(
                "Предыдущее воздействие дало подтверждённое ухудшение или "
                "недостаточный практически значимый результат. Прежний R02 "
                "не предлагается повторно автоматически; оценить причины, "
                "оставшийся бюджет и иной отдельно допущенный метод. "
                "Штатный заряд при установленной необходимости оценивается отдельно."))
    if prior==ServiceNextAction.ASSESS_OPERATIONAL_FITNESS.value:
        return D01D18NextAction(**base,action="ASSESS_OPERATIONAL_FITNESS",
            question="Соответствует ли достигнутая функция реальному назначению АКБ?",
            explanation=(
                "Сопоставимое независимое испытание подтверждает достаточную "
                "функцию. Восстановительные воздействия завершить; отдельная "
                "потребность в штатном заряде рассматривается независимо."))
    if prior==ServiceNextAction.REVIEW_OTHER_METHOD.value:
        return D01D18NextAction(**base,action="REVIEW_ALTERNATE_METHOD",
            question="Какой иной отдельно обоснованный метод допустим при оставшемся бюджете?",
            explanation=(
                "После предыдущего воздействия функция осталась недостаточной. "
                "Не повторять автоматически прежний R02 по его старому review; "
                "проверить результат, точную причину дефицита, оставшийся "
                "бюджет и независимое основание альтернативы."))
    if prior==ServiceNextAction.CONFIRM_USEFUL_FUNCTION.value:
        return D01D18NextAction(**base,action="CONFIRM_USEFUL_FUNCTION",
            question="Достаточна ли функция для реального назначения батареи?",
            explanation=(
                "Практически значимое улучшение поддержано сопоставимыми "
                "измерениями, но эксплуатационная достаточность ещё не "
                "установлена. Не назначать следующий R02 без проверки функции."))
    if prior==ServiceNextAction.REPEAT_MATCHED_MEASUREMENT.value:
        return D01D18NextAction(**base,action="REPEAT_COMPARABLE_FUNCTION",
            question="Можно ли получить сопоставимое измерение функции?",
            explanation=(
                "Результаты до и после воздействия несопоставимы; отсутствие "
                "эффекта НЕ доказано. Не назначать повторный R02 по "
                "неопределённому результату; использовать исходный D11/D18 "
                "функциональный протокол при практической необходимости."))
    if prior==ServiceNextAction.COLLECT_COMPARABLE_EVIDENCE.value:
        return D01D18NextAction(**base,action="REVIEW_EFFECT_UNCERTAINTY",
            question="Позволяет ли погрешность измерений различить полезный эффект?",
            explanation=(
                "Эффект недостаточно определён; это не подтверждение "
                "непродуктивности метода и не основание автоматически повторять его."))
    if decision.strategy is ServiceStrategy.RECOVERY_REVIEW:
        from application.research_reviewed_recovery_publisher import (
            publish_current_recovery_r02,
        )
        candidates=await publish_current_recovery_r02(app,battery_id)
        # Review alone is NOT executable: existing source owner and immutable
        # reviewed Step method must also exist at time of selection/START.
        current=[x for x in candidates if x.program_id and x.version]
        if current:
            from runtime.ui.telegram.research_program_catalog import (
                program_selection_token,
            )
            # Show the actual reviewed Step source, not a random-looking
            # program hash or a fabricated efficacy ranking.
            catalog=getattr(app,"_user_recipe_catalog",None)
            library=None
            if catalog is not None:
                from runtime.charge.programs.research_program_library import (
                    ResearchProgramLibrary)
                from runtime.charge.programs.native_recipe_draft_library import (
                    NativeRecipeDraftLibrary)
                library=ResearchProgramLibrary(
                    catalog.library,
                    NativeRecipeDraftLibrary(
                        catalog.library.root.parent/"native_recipe_drafts"))
            def describe_method(item):
                if library is None:
                    return item.program_id+" v"+str(item.version)
                try:
                    document=library.load(item.program_id,item.version)
                    stages=(stage for stage in document["stages"]
                            if stage.get("operation")=="desulf")
                    method=next(stages)
                    source=method["method_profile"]["document"]
                    return (str(source["name"])+" v"+str(source["version"])+
                            " · "+str(method["method_reference"]))
                except (KeyError,ValueError,TypeError,OSError,StopIteration):
                    return item.program_id+" v"+str(item.version)
            choices=tuple(
                ("v2_research_pick_id:"+
                 program_selection_token(item.program_id,item.version),
                 describe_method(item))
                for item in current)
            if len(choices)>1:
                return D01D18NextAction(**base,
                    action="REVIEWED_RECOVERY_OPTIONS",
                    question="Какой метод применим к установленному дефициту и бюджету?",
                    explanation=(
                        "Есть несколько отдельно допущенных R02. Научного "
                        "основания предпочесть первый по порядку публикации "
                        "нет; оператору доступны варианты для сравнения "
                        "назначения и оставшегося бюджета. Ни один не START."),
                    method_options=choices)
            callback,label=choices[0]
            return D01D18NextAction(**base,action="REVIEWED_RECOVERY",
                question="Отвечает ли утверждённый метод установленному дефициту?",
                explanation=(
                    "Недостаточная функция независимо подтверждена после "
                    "надлежащей штатной подготовки либо известной истории "
                    "потери. Показан отдельно проверенный R02/Step; выбор "
                    "откроет предпросмотр, но не запускает DESULF."),
                action_callback=callback,
                action_label="Рассмотреть проверенный R02")
        return D01D18NextAction(**base,action="RECOVERY_REVIEW_NO_METHOD",
            question="Есть ли физически допустимый reviewed recovery method?",
            explanation=(
                "Основание недостаточной функции есть, но оригинальный "
                "исполняемый метод или его физический владелец не допущен. "
                "Не заменять R02 выдуманным MIX/HV или КТЦ."))
    # Remaining ServiceStrategy OBSERVE/DIAGNOSTIC: only a specific
    # missing scientific question, never a numerical voltage classifier.
    review=await registry.latest_service_review(battery_id)
    evidence=review.evidence if (review is not None
                                and review.current is True
                                and review.identity==record.identity) else None
    if (evidence is not None
            and evidence.history_kind=="confirmed_loss"
            and evidence.history_reference.strip()):
        return D01D18NextAction(**base,action="TARGETED_RETENTION_OBSERVATION",
            question=(
                "Сохраняется ли наблюдавшаяся потеря заряда при сопоставимых "
                "температуре, внешней нагрузке и фактическом отстое?"),
            explanation=(
                "Подтверждена независимая история потери. Использовать "
                "имеющуюся D01/SG и запланировать сравнимое пассивное "
                "наблюдение; RD Output OFF не доказывает отсутствия "
                "внешнего потребления. Не вычислять химический саморазряд "
                "или доступную ёмкость по двум U."),
            action_callback="v2_d01_observe",
            action_label="Измерить D01 при следующем наблюдении")
    if "original_sg_cell_imbalance_requires_verification" in history:
        return D01D18NextAction(**base,action="SG_VERIFICATION",
            question=(
                "Сохраняется ли межбаночный разрыв SG при сопоставимых "
                "температуре, подготовке и доступе к flooded банкам?"),
            explanation=(
                "В оригинальном реестре SG есть межбаночный разбаланс. "
                "Повторить целевое измерение плотности по исходной методике "
                "при физической доступности; SG не доказывает внутреннее "
                "КЗ и не даёт разрешения на повышенное напряжение."))
    if (evidence is None
            or evidence.ordinary_charge_needed is None):
        return D01D18NextAction(**base,action="CHECK_CHARGE_NEED",
            question="Требуется ли обычный заряд по условиям эксплуатации?",
            explanation=(
                "Нужна независимая оценка потребности в штaтном заряде, "
                "а не ещё одна точка U как суррогат SOC. "
                "Используйте существующую команду /battery_need да|нет|неизвестно "
                "для выбранной АКБ; запись ссылается на сообщение оператора."))
    return D01D18NextAction(**base,action="MEASURE_USEFUL_FUNCTION",
        question="Достаточна ли эксплуатационная функция после подготовки?",
        explanation=(
            "Потребность в заряде оценена, но полезная функция не "
            "подтверждена. Используйте существующий /service_assess для "
            "независимого документированного результата, либо "
            "/battery_pair для сопоставимого Q/нагрузочного протокола "
            "когда он действительно нужен. Не назначать D18 разряд без "
            "BW600/XH A1–A7 и отдельной методики."))


__all__=["D01D18NextAction","project_existing_d01_d18_action"]
