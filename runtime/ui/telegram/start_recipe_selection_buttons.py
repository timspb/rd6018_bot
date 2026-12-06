"""Telegram callbacks and preview keyboards for pending battery START."""
from __future__ import annotations

from dataclasses import replace

from aiogram import F
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_session import require_supported_native_execution
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.ui.telegram.charge import CHARGE_CALLBACK_DATA


def _preview_keyboard(start_callback: str) -> InlineKeyboardMarkup:
    """Build the existing two-row START preview keyboard."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Запустить", callback_data=start_callback)],
        [InlineKeyboardButton(text="⬅️ Режимы", callback_data=CHARGE_CALLBACK_DATA)],
    ])


def _recipe_preview_keyboard(app, start_callback: str,
                             *, battery_id: str | None = None) -> InlineKeyboardMarkup:
    """Add the selectable user/native recipe choices to the START preview."""
    original = _preview_keyboard(start_callback)
    catalog = getattr(app, "_user_recipe_catalog", None)
    if catalog is None:
        return original
    rows = list(original.inline_keyboard)
    choices = []
    for name in catalog.active_recipes():
        versions = catalog.library.versions(name)
        if not versions:
            continue
        version = versions[-1]
        data = f"v2_recipe_pick:{name}:{version}"
        if len(data.encode("utf-8")) <= 64:
            choices.append(InlineKeyboardButton(
                text=f"Рецепт {name} v{version}", callback_data=data,
            ))
    # One compact route to the whole battery-specific D34 library. The
    # paged browser, unlike the former hardcoded first-three alphabetical
    # listing, never hides the other published compatible programmes.
    research_root=catalog.library.root/"_programs"
    # The same entry works before the FIRST publication: the existing
    # battery-specific browser may source-pin an approved S01 automatically.
    # No START or hardware action occurs while opening the catalogue.
    program_library_available=(
        battery_id is not None or research_root.is_dir())
    # Saved native recipe copies reuse the same pending START transaction.
    native_store = NativeRecipeDraftLibrary(
        catalog.library.root.parent / "native_recipe_drafts"
    )
    for name in native_store.list_drafts():
        versions = native_store.versions(name)
        if not versions:
            continue
        version = versions[-1]
        data = f"v2_native_pick:{name}:{version}"
        if len(data.encode("utf-8")) <= 64:
            choices.append(InlineKeyboardButton(
                text=f"Штатная копия {name} v{version}", callback_data=data,
            ))
    if choices:
        rows[1:1] = [[choice] for choice in choices[:24]]
    elif not program_library_available:
        rows.insert(1, [InlineKeyboardButton(
            text="Создать рецепт", callback_data="recipes:create",
        )])
    if program_library_available:
        # Keep the library entry ALWAYS visible even with 24 other recipes.
        # This one button replaces the old arbitrary 'first three' D34 list.
        rows.insert(1,[InlineKeyboardButton(
            text="📚 Программы АКБ",callback_data="v2_research_list:0")])
    if battery_id is not None:
        # D01 is operator-requested Native read, not a START or another
        # sensor recorder. Keep all pending charge selections unchanged.
        from runtime.ui.telegram.d01_context import d01_battery_token
        binding=d01_battery_token(battery_id)
        rows.insert(1,[
            InlineKeyboardButton(
                text="🔎 D01 · Измерить",
                callback_data="v2_d01_begin:"+binding),
            InlineKeyboardButton(
                text="🧭 Решение D18",
                callback_data="v2_d01_assess:"+binding),
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _reset_research_selection(pending):
    """Preserve old pending START shapes while new wizards clear D34 choice."""
    if hasattr(pending,"research_program_id"):
        return {"research_program_id":None,"research_program_version":None}
    return {}


def install_start_recipe_selection_routes(
    app,
    *,
    pending_start,
    acknowledge,
    answer,
    preview_keyboard,
) -> None:
    """Register existing recipe choices on the shared pending START state."""

    async def _browse_research(user_id:int,page:int):
        from runtime.ui.telegram.research_program_browser import browser_page
        pending=pending_start.get(user_id)
        catalog=getattr(app,"_user_recipe_catalog",None)
        if pending is None or catalog is None:
            return ("Сначала выберите АКБ и цель обслуживания.",None)
        from application.research_service_program_publisher import (
            publish_current_model_s01,
        )
        publication=await publish_current_model_s01(
            catalog,pending.battery_id)
        from application.research_reviewed_recovery_publisher import (
            publish_current_recovery_r02,
        )
        recovery=await publish_current_recovery_r02(
            app,pending.battery_id)
        from application.research_r01_service_publisher import (
            publish_current_recovery_r01,
        )
        r01=await publish_current_recovery_r01(
            app,pending.battery_id,publication)
        from application.research_mix_service_publisher import (
            publish_current_recovery_mix,
        )
        from application.research_mix_service_publisher import publish_current_mix
        from pb_domain import ChargeIntent
        mix=await publish_current_recovery_mix(
            catalog,pending.battery_id)
        conditioning_mix=await publish_current_mix(
            catalog,pending.battery_id,ChargeIntent.CONDITIONING)
        from application.research_load_test_service_publisher import (
            publish_current_load_test,
        )
        load=await publish_current_load_test(
            app,pending.battery_id,publication)
        current_auto={
            (item.program_id,item.version)
            for item in (publication,*recovery,*r01,mix,conditioning_mix,load)
            if item.program_id is not None}
        body,markup=browser_page(
            catalog,pending.battery_id,page,
            current_auto=current_auto,restrict_auto=True)
        if publication.status in (
                "NO_CURRENT_NORMAL_REVIEW","NO_EXACT_MODEL_METHOD",
                "NO_EXECUTABLE_MANUFACTURER_FINISH"):
            body+=(
                "\nАвтоматическая S01 не опубликована: для этой АКБ "
                "нет актуального модельного NORMAL/FINISH. "
                "Штатный одиночный заряд остаётся доступен.")
        return body,markup

    @app.router.callback_query(F.data=="v2_d01_observe")
    @app.router.callback_query(F.data.startswith("v2_d01_begin:"))
    @app.router.callback_query(F.data.startswith("v2_d01_assess:"))
    @app.router.callback_query(F.data.startswith("v2_d01_repeat:"))
    @app.router.callback_query(F.data.startswith("v2_d01_decide:"))
    @app.router.callback_query(F.data.startswith("v2_research_list:"))
    @app.router.callback_query(F.data.startswith("v2_research_pick_id:"))
    @app.router.callback_query(F.data.startswith("v2_research_pick:"))
    async def pick_research_program_handler(call):
        if not await app._check_chat_and_respond(call):
            return
        user_id=call.from_user.id if call.from_user else 0
        data=str(call.data)
        if (data=="v2_d01_observe"
                or data.startswith((
                    "v2_d01_begin:","v2_d01_assess:",
                    "v2_d01_repeat:","v2_d01_decide:"))):
            if data=="v2_d01_observe":
                # Old D34.35 button has no original battery identity.
                # Never silently reinterpret it for a newly selected AKБ.
                await acknowledge(
                    call,"Откройте D01 из текущего выбора АКБ",
                    show_alert=True)
                return
            pending=pending_start.get(user_id)
            if pending is None or not getattr(pending,"battery_id",None):
                await acknowledge(call,"Сначала выберите АКБ",
                                  show_alert=True)
                return
            from runtime.ui.telegram.d01_context import (
                d01_context_token,d01_battery_token,
            )
            from battery_registry import get_battery
            selected_id=pending.battery_id
            try:
                registered=await get_battery(selected_id)
                if registered is None:
                    raise ValueError("battery missing")
                token=d01_context_token(
                    user_id=user_id,battery_id=selected_id,
                    registry_snapshot=registered.registry_snapshot)
                if data.startswith(("v2_d01_begin:","v2_d01_assess:")):
                    if data.partition(":")[2]!=d01_battery_token(selected_id):
                        await acknowledge(
                            call,"Изменён выбор АКБ. Откройте новое меню.",
                            show_alert=True)
                        return
                if data.startswith(("v2_d01_repeat:","v2_d01_decide:")):
                    if data.partition(":")[2]!=token:
                        await acknowledge(
                            call,"Выбрана другая АКБ или изменился реестр. "
                                 "Начните D01 из текущего выбора.",
                            show_alert=True)
                        return
                from application.d01_d18_action_projection import (
                    project_existing_d01_d18_action,
                )
                from runtime.ui.telegram.passive_rd_d01_report import (
                    format_passive_rd_d01,format_d01_d18_followup,
                )
                d01=None
                if data.startswith(("v2_d01_begin:","v2_d01_repeat:")):
                    from application.passive_rd_d01 import (
                        observe_operator_passive_d01,
                    )
                    d01=await observe_operator_passive_d01(
                        app,selected_id)
                    message=format_passive_rd_d01(d01)
                else:
                    # History-only D18 from original registry/SQLite. There
                    # is NO fresh sensor read or compulsory D01 before START.
                    message=(
                        "🧭 <b>D18 · решение по накопленной истории</b>"
                        "\nНовый опрос Native не выполнялся.")
                follow=await project_existing_d01_d18_action(
                    app=app,battery_id=selected_id,
                    current_d01=(
                        d01.sample if d01 is not None
                        and d01.status=="MEASURED_RD_OUTPUT_OFF"
                        else None))
                message+="\n\n"+format_d01_d18_followup(follow)
                # Same selected battery and registration must still be true
                # AFTER all async reads before a callback is returned.
                current=pending_start.get(user_id)
                actual=await get_battery(selected_id)
                if (current is None
                        or current.battery_id!=selected_id
                        or actual is None
                        or actual.registry_snapshot!=registered.registry_snapshot):
                    raise ValueError("D01 battery selection changed")
            except (ValueError,TypeError,KeyError,OSError,
                    RuntimeError,ConnectionError,TimeoutError):
                await acknowledge(
                    call,"D01: контекст АКБ или данные изменились",
                    show_alert=True)
                return
            rows=[]
            if (follow.action_callback is not None
                    and follow.action_label is not None):
                callback=(
                    "v2_d01_repeat:"+token
                    if follow.action_callback=="v2_d01_observe"
                    else follow.action_callback)
                rows.append([InlineKeyboardButton(
                    text=follow.action_label,callback_data=callback)])
            for method_callback,method_label in follow.method_options:
                rows.append([InlineKeyboardButton(
                    text="R02 · "+method_label[:48],
                    callback_data=method_callback)])
            if follow.action!="STOP_SAFETY":
                rows.append([
                    InlineKeyboardButton(
                        text="🔁 D01",callback_data="v2_d01_repeat:"+token),
                    InlineKeyboardButton(
                        text="🧭 D18 без опроса",
                        callback_data="v2_d01_decide:"+token),
                ])
            rows.append([InlineKeyboardButton(
                text="⬅️ Режимы",callback_data=CHARGE_CALLBACK_DATA)])
            await acknowledge(call)
            await answer(call,message,reply_markup=InlineKeyboardMarkup(
                inline_keyboard=rows))
            return
        if str(call.data).startswith("v2_research_list:"):
            try:
                page=int(str(call.data).split(":",1)[1])
                if not 0<=page<=100000:
                    raise ValueError("invalid requested page")
                text,markup=await _browse_research(user_id,page)
            except (ValueError,OSError,TypeError):
                await acknowledge(call,"Недоступна библиотека программ",
                                  show_alert=True)
                return
            await acknowledge(call)
            await call.message.answer(
                text,reply_markup=markup,parse_mode="HTML")
            return
        pending=pending_start.get(user_id)
        catalog=getattr(app,"_user_recipe_catalog",None)
        if pending is None or catalog is None:
            await acknowledge(call,"Сначала выберите АКБ и режим",
                              show_alert=True)
            return
        try:
            from runtime.charge.programs.research_program_library import ResearchProgramLibrary
            callback=str(call.data)
            if callback.startswith("v2_research_pick_id:"):
                from runtime.ui.telegram.research_program_catalog import program_for_token
                token=callback.partition(":")[2]
                resolved=program_for_token(catalog,pending.battery_id,token)
                if resolved is None:
                    raise ValueError("Программа изменена, выберите её заново")
                name,version=resolved.program_id,resolved.version
            else:
                _,name,version_text=callback.split(":")
                version=int(version_text)
            research=ResearchProgramLibrary(
                catalog.library,NativeRecipeDraftLibrary(
                    catalog.library.root.parent/"native_recipe_drafts"))
            doc=research.load(name,version)
            if doc["battery_id"]!=pending.battery_id:
                raise ValueError("Исследовательская программа создана для другой АКБ")
            if name.startswith("S01_model_normal_"):
                from application.research_service_program_publisher import (
                    publish_current_model_s01,
                )
                current=await publish_current_model_s01(
                    catalog,pending.battery_id)
                if (current.program_id!=name
                        or current.version!=version):
                    raise ValueError(
                        "Модельная S01 изменилась: выберите актуальную версию")
            if name.startswith("R02_reviewed_step_"):
                from application.research_reviewed_recovery_publisher import (
                    publish_current_recovery_r02,
                )
                current=await publish_current_recovery_r02(
                    app,pending.battery_id)
                if (name,version) not in {
                        (item.program_id,item.version) for item in current}:
                    raise ValueError(
                        "Метод восстановления изменился: обновите каталог")
            if name.startswith("R01_reviewed_cv_"):
                from application.research_r01_service_publisher import (
                    publish_current_recovery_r01,
                )
                from application.research_service_program_publisher import (
                    publish_current_model_s01,
                )
                model=await publish_current_model_s01(
                    catalog,pending.battery_id)
                current=await publish_current_recovery_r01(
                    app,pending.battery_id,model)
                if (name,version) not in {
                        (item.program_id,item.version) for item in current}:
                    raise ValueError(
                        "R01 или модельный метод изменился: обновите каталог")
            if name.startswith(("M01_reviewed_mix_","M02_reviewed_mix_")):
                from application.research_mix_service_publisher import (
                    publish_current_mix,
                )
                from pb_domain import ChargeIntent
                checked_intent=(ChargeIntent.CONDITIONING
                    if name.startswith("M02_reviewed_mix_")
                    else ChargeIntent.RECOVERY)
                current=await publish_current_mix(
                    catalog,pending.battery_id,checked_intent)
                if (current.program_id!=name
                        or current.version!=version):
                    raise ValueError(
                        "MIX допуск изменился: обновите каталог")
            if name.startswith("S02_reviewed_load_"):
                from application.research_load_test_service_publisher import (
                    publish_current_load_test,
                )
                from application.research_service_program_publisher import (
                    publish_current_model_s01,
                )
                model=await publish_current_model_s01(
                    catalog,pending.battery_id)
                current=await publish_current_load_test(
                    app,pending.battery_id,model)
                if (current.program_id!=name
                        or current.version!=version):
                    raise ValueError(
                        "LOAD_TEST или модельный метод изменился: обновите каталог")
            # All methods are still fully revalidated by ONE actual START;
            # this UI selection is data-only and cannot energize RD/BW.
        except (ValueError,OSError,KeyError,FileNotFoundError) as exc:
            await acknowledge(call,str(exc)[:180],show_alert=True)
            return
        # Selecting a clearly labelled automated S01/R02 also selects its
        # exact original intent, without any second START or review grant.
        # The confirmation explicitly shows that intent to the operator.
        from pb_domain import ChargeIntent
        chosen_intent=(
            ChargeIntent.CONDITIONING if name.startswith("M02_reviewed_mix_")
            else ChargeIntent.RECOVERY if name.startswith((
                "R02_reviewed_step_","M01_reviewed_mix_"))
            else ChargeIntent.NORMAL if name.startswith((
                "S01_model_normal_","R01_reviewed_cv_",
                "S02_reviewed_load_"))
            else pending.intent)
        pending_start[user_id]=replace(
            pending,recipe_id=None,recipe_version=None,
            native_recipe_name=None,native_recipe_version=None,
            research_program_id=name,research_program_version=version,
            intent=chosen_intent)
        await acknowledge(call)
        from runtime.ui.telegram.research_program_preview import (
            preview_research_program,
        )
        selected=preview_research_program(doc)
        if name.startswith((
                "S01_model_normal_","R02_reviewed_step_",
                "R01_reviewed_cv_","M01_reviewed_mix_",
                "M02_reviewed_mix_","S02_reviewed_load_")):
            selected+=(
                "\nРежим START: "+chosen_intent.value+
                ". Физический допуск и текущая оценка проверяются при START.")
        await answer(
            call,selected,
            reply_markup=preview_keyboard("v2_battery_start"))

    @app.router.callback_query(F.data.startswith("v2_native_pick:"))
    async def pick_native_recipe_handler(call):
        if not await app._check_chat_and_respond(call):
            return
        user_id = call.from_user.id if call.from_user else 0
        pending = pending_start.get(user_id)
        catalog = getattr(app, "_user_recipe_catalog", None)
        if pending is None or catalog is None:
            await acknowledge(call, "Нет ожидающего START", show_alert=True)
            return
        try:
            _, name, version_text = str(call.data).split(":")
            version = int(version_text)
            library = NativeRecipeDraftLibrary(
                catalog.library.root.parent / "native_recipe_drafts"
            )
            from runtime.charge.programs.native_recipe_session import select_native_recipe_version
            selected = select_native_recipe_version(
                library, name, version, profile=pending.profile, intent=pending.intent,
            )
        except (ValueError, KeyError, OSError, FileNotFoundError) as exc:
            await acknowledge(call, str(exc)[:180], show_alert=True)
            return
        pending_start[user_id] = replace(
            pending, recipe_id=None, recipe_version=None,
            native_recipe_name=name, native_recipe_version=version,
            **_reset_research_selection(pending),
        )
        await acknowledge(call)
        await answer(
            call, f"Выбрана копия {name} v{version} ({selected.profile} · {selected.intent}). "
                  "Нажмите START для запуска выбранной версии.",
            reply_markup=preview_keyboard("v2_battery_start"),
        )

    @app.router.callback_query(F.data.startswith("v2_recipe_pick:"))
    async def pick_recipe_handler(call):
        if not await app._check_chat_and_respond(call):
            return
        user_id = call.from_user.id if call.from_user else 0
        pending = pending_start.get(user_id)
        catalog = getattr(app, "_user_recipe_catalog", None)
        if pending is None or catalog is None:
            await acknowledge(call, "Сначала выберите АКБ и режим", show_alert=True)
            return
        try:
            _, name, version_text = str(call.data).split(":")
            version = int(version_text)
            if name not in catalog.active_recipes():
                raise ValueError("Рецепт архивирован")
            recipe = catalog.library.load(name, version)
            report = inspect_recipe(recipe)
            if not report.admissible_structure:
                raise ValueError("; ".join(report.problems))
        except (ValueError, OSError) as exc:
            await acknowledge(call, str(exc)[:180], show_alert=True)
            return
        pending_start[user_id] = replace(
            pending, recipe_id=name, recipe_version=version,
            native_recipe_name=None, native_recipe_version=None,
            **_reset_research_selection(pending),
        )
        await acknowledge(call)
        await answer(
            call, f"Выбран {name} v{version}. START запустит этот рецепт.",
            reply_markup=preview_keyboard("v2_battery_start"),
        )


__all__ = [
    "_preview_keyboard",
    "_recipe_preview_keyboard",
    "install_start_recipe_selection_routes",
]
