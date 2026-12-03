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
    program_library_available=research_root.is_dir()
    if program_library_available and battery_id is not None:
        from runtime.ui.telegram.research_program_catalog import published_for_battery
        program_library_available=bool(published_for_battery(catalog,battery_id))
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

    from aiogram.filters import Command

    async def _browse_research(user_id:int,page:int):
        from runtime.ui.telegram.research_program_browser import browser_page
        pending=pending_start.get(user_id)
        catalog=getattr(app,"_user_recipe_catalog",None)
        if pending is None or catalog is None:
            return ("Сначала выберите АКБ и цель обслуживания.",None)
        return browser_page(catalog,pending.battery_id,page)

    @app.router.callback_query(F.data.startswith("v2_research_list:"))
    async def open_research_browser(call):
        if not await app._check_chat_and_respond(call):
            return
        user=int(call.from_user.id if call.from_user else 0)
        try:
            page=int(str(call.data).split(":",1)[1])
            if not 0<=page<=100000:
                raise ValueError("invalid requested page")
            text,markup=await _browse_research(user,page)
        except (ValueError,OSError,TypeError):
            await acknowledge(call,"Недоступна библиотека программ",
                              show_alert=True)
            return
        await acknowledge(call)
        await call.message.answer(text,reply_markup=markup,parse_mode="HTML")

    @app.router.message(Command("programs"))
    async def list_research_browser(message):
        if not await app._check_chat_and_respond(message):
            return
        user=int(message.from_user.id if message.from_user else 0)
        try:
            text,markup=await _browse_research(user,0)
        except (ValueError,OSError,TypeError):
            text,markup="Библиотека программ недоступна.",None
        await message.answer(text,reply_markup=markup,parse_mode="HTML")

    @app.router.callback_query(F.data.startswith("v2_research_pick_id:"))
    @app.router.callback_query(F.data.startswith("v2_research_pick:"))
    async def pick_research_program_handler(call):
        if not await app._check_chat_and_respond(call):
            return
        user_id=call.from_user.id if call.from_user else 0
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
            # All methods are still fully revalidated by ONE actual START;
            # this UI selection is data-only and cannot energize RD/BW.
        except (ValueError,OSError,KeyError,FileNotFoundError) as exc:
            await acknowledge(call,str(exc)[:180],show_alert=True)
            return
        pending_start[user_id]=replace(
            pending,recipe_id=None,recipe_version=None,
            native_recipe_name=None,native_recipe_version=None,
            research_program_id=name,research_program_version=version)
        await acknowledge(call)
        from runtime.ui.telegram.research_program_browser import program_browser_markup
        from html import escape
        stages=doc["stages"]
        operation_labels={
            "diagnostics":"Диагностика","native":"Заряд",
            "finish":"FINISH","mix":"MIX","desulf":"DESULF",
            "step":"Step","rest":"REST","capacity":"CAPACITY",
            "analysis":"Анализ","disposition":"Решение",
            "manual":"Измерение","bw_discharge":"Разряд",
        }
        stages_display=" → ".join(operation_labels.get(stage["operation"],
                             stage["operation"]) for stage in stages)
        selected=(
            f"<b>{escape(name)} · v{version}</b>\n"
            f"{escape(stages_display)}\n"
            f"Бюджет: {doc['limits']['max_total_s']:g} с, "
            f"{doc['limits']['max_transitions']} переходов.\n"
            "Один START, существующие физические владельцы. "
            "Выбор метода не разрешает включение оборудования.")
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
