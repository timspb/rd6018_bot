"""Compact paged D34 programme selection in the ORIGINAL pending START wizard.

Selection callback still belongs to start_recipe_selection_buttons. This
browser cannot issue START, switch XH/RD/BW or extend a method's safe limits.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton,InlineKeyboardMarkup

from runtime.ui.telegram.research_program_catalog import (
    published_for_battery,page_for_battery,program_selection_token,
)


def program_browser_markup(items,*,page=0,total=1):
    rows=[]
    for item in items:
        callback="v2_research_pick_id:"+program_selection_token(
            item.program_id,item.version)
        name=(item.program_id[:42]+"…" if len(item.program_id)>42
              else item.program_id)
        if item.program_id.startswith("S01_model_normal_"):
            name=("Штатный заряд + FINISH"
                  if "finish" in item.operations else "Штатный заряд")
        elif item.program_id.startswith("R02_reviewed_step_"):
            name="Восстановление · проверенный Step"
        elif item.program_id.startswith("R01_reviewed_cv_"):
            name="R01 · дополнительный CV по показаниям"
        elif item.program_id.startswith("M01_reviewed_mix_"):
            name="MIX · проверенное перемешивание"
        elif item.program_id.startswith("M02_reviewed_mix_"):
            name="MIX · независимый CONDITIONING"
        elif item.program_id.startswith("S02_reviewed_load_"):
            name="LOAD_TEST · проверенная проба"
        rows.append([InlineKeyboardButton(
            text=f"{name} · v{item.version} · {len(item.operations)} этапов",
            callback_data=callback)])
    pager=[]
    if page>0:
        pager.append(InlineKeyboardButton(
            text="←",callback_data=f"v2_research_list:{page-1}"))
    if page+1<total:
        pager.append(InlineKeyboardButton(
            text="→",callback_data=f"v2_research_list:{page+1}"))
    if pager:
        rows.append(pager)
    rows.append([InlineKeyboardButton(
        text="⬅ К выбору АКБ",callback_data="ui:nav.charge")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def browser_page(catalog,battery_id,page=0,*,current_auto=None,
                 restrict_auto=False):
    programs=published_for_battery(catalog,battery_id)
    if restrict_auto:
        # Auto-generated S01/R02 historical editions stay immutable on disk,
        # but are offered only if current sources still qualify them. An
        # explicit user-published research programme remains independent.
        current_set=(
            {current_auto} if isinstance(current_auto,tuple)
            and len(current_auto)==2
            and isinstance(current_auto[0],str)
            else set(current_auto or ()))
        programs=tuple(
            p for p in programs
            if not p.program_id.startswith((
                "S01_model_normal_","R02_reviewed_step_",
                "R01_reviewed_cv_","M01_reviewed_mix_",
                "M02_reviewed_mix_","S02_reviewed_load_"))
            or (p.program_id,p.version) in current_set)
    items,selected,total=page_for_battery(programs,page)
    body=(f"📚 <b>Программы для выбранной АКБ</b> · "
          f"{len(programs)} сохранено\n"
          f"Страница {selected+1}/{total}" if total
          else "Для этой АКБ пока нет опубликованных составных программ.")
    body+="\nВыбор не запускает оборудование; START проверяет все методы повторно."
    return body,program_browser_markup(items,page=selected,total=total)


__all__=["program_browser_markup","browser_page"]
