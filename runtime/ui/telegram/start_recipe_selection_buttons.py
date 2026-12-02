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


def _recipe_preview_keyboard(app, start_callback: str) -> InlineKeyboardMarkup:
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
    # Published D34 compositions: only a few most recent choices in the
    # EXISTING preview; no separate multi-button research workbench.
    from runtime.charge.programs.research_program_library import ResearchProgramLibrary
    research=ResearchProgramLibrary(
        catalog.library,NativeRecipeDraftLibrary(
            catalog.library.root.parent / "native_recipe_drafts"))
    if research.root.is_dir():
        offered=0
        for program_dir in sorted(research.root.iterdir()):
            if not program_dir.is_dir() or offered>=3:
                continue
            try:
                versions=research.versions(program_dir.name)
                if not versions:
                    continue
                revision=versions[-1]
                program=research.load(program_dir.name,revision)
                key=f"v2_research_pick:{program_dir.name}:{revision}"
                if len(key.encode("utf-8"))<=64:
                    choices.append(InlineKeyboardButton(
                        text=f"Исследование {program_dir.name} v{revision}",
                        callback_data=key))
                    offered+=1
            except (ValueError,OSError,KeyError):
                continue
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
    else:
        rows.insert(1, [InlineKeyboardButton(
            text="Создать рецепт", callback_data="recipes:create",
        )])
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
            _,name,version_text=str(call.data).split(":")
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
        await answer(
            call,f"Выбрана исследовательская программа {name} v{version}. "
                 "START запустит одну штатную сессию с начальной диагностикой при Output OFF.",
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
