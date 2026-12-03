"""Read-only, branch-aware preview of an ORIGINAL pinned D34 programme.

A published programme is a graph, not the concatenation of every stage in
the library. The default route and explicitly conditional alternatives are
shown without deciding anything or admitting another hardware action.
"""
from __future__ import annotations

from collections import Counter
from html import escape
from typing import Mapping


_NAMES={
    "diagnostics":"Диагностика",
    "native":"Штатный заряд",
    "main":"Штатный заряд",
    "finish":"FINISH",
    "mix":"MIX",
    "desulf":"DESULF",
    "step":"Воздействие",
    "rest":"Отдых",
    "capacity":"Ёмкость",
    "analysis":"Анализ",
    "disposition":"Итог",
    "manual":"Измерение",
    "bw_discharge":"Разряд",
}
_STATES={
    "NO_EFFECT":"цель не достигнута",
    "GOAL_REACHED":"цель достигнута",
    "COMPLETED":"этап завершён",
    "PLANNED_DOSE":"доза достигнута",
    "REPEATS_EXHAUSTED":"повторы исчерпаны",
}


def _labels(stages):
    total=Counter(stage["operation"] for stage in stages)
    seen=Counter()
    result={}
    for stage in stages:
        kind=stage["operation"]
        seen[kind]+=1
        name=_NAMES.get(kind,kind)
        if total[kind]>1:
            name+=f" {seen[kind]}"
        result[stage["id"]]=name
    return result


def _fallback_path(source,graph):
    """Follow explicit fallback edges only, observing the bounded graph."""
    path=[]
    visited=set()
    node=source
    while node in graph and node not in visited:
        visited.add(node)
        path.append(node)
        stage=graph[node]
        edge=next((x for x in stage["transitions"] if "when" not in x),None)
        node=edge["to"] if edge is not None else None
    if node is not None and node in visited:
        path.append("↻")
    return path


def _condition(condition,stage):
    if (isinstance(condition,Mapping)
            and set(condition)=={"stage","status"}):
        status=condition["status"]
        if (stage.get("method_profile",{}).get("kind")=="function"
                and condition["stage"]==stage["id"]
                and status=="NO_EFFECT"):
            return "не подтверждена достаточная функция после заряда"
        return _STATES.get(status,str(status)).lower()
    return "опубликованное условие"


def preview_research_program(program):
    """Compact HTML text for the original pending START selection.

    Source: the same pinned programme the existing START consumes; NEVER
    an inferred required stage sequence, battery diagnosis, or an ON grant.
    """
    if not isinstance(program,Mapping):
        raise ValueError("pinned research programme required")
    stages=program.get("stages")
    if not isinstance(stages,list) or not stages:
        raise ValueError("original nonempty D18 stage graph required")
    graph={stage["id"]:stage for stage in stages}
    if len(graph)!=len(stages):
        raise ValueError("duplicate D18 stage id")
    labels=_labels(stages)
    def show_path(nodes):
        return " → ".join(
            escape(labels.get(name,name))
            for name in nodes
        )
    for stage in stages:
        for edge in stage["transitions"]:
            if edge["to"] not in graph:
                raise ValueError("unresolved published D18 route")
    base=_fallback_path(stages[0]["id"],graph)
    lines=[
        f"<b>{escape(program['id'])} · v{program['version']}</b>",
        f"Цель: {escape(str(program['purpose']))}",
        "<b>Ветвь по умолчанию</b>",
        show_path(base),
    ]
    conditional=[
        (stage,edge) for stage in stages
        for edge in stage["transitions"] if "when" in edge
    ]
    if conditional:
        lines.append("<b>Ветви по результатам анализа</b>")
        shown=0
        for stage,edge in conditional:
            alternate=_fallback_path(edge["to"],graph)
            heading=(f"• {escape(labels[stage['id']])}: "
                     f"{escape(_condition(edge['when'],stage))}")
            line=heading+"\n  ↳ "+show_path(alternate)
            # Telegram has a 4096-character message limit. This is purely a
            # display limit; omitted branches still remain in the original
            # pinned programme and are executed by D18 if their rules match.
            if sum(len(x) for x in lines)+len(line)>3400:
                break
            lines.append(line)
            shown+=1
        if shown<len(conditional):
            lines.append(f"Ещё {len(conditional)-shown} ветвей в программе.")
    else:
        lines.append("Развилок нет.")
    limits=program["limits"]
    lines.extend([
        f"Общий лимит: {float(limits['max_total_s']):g} с, "
        f"{limits['max_transitions']} переходов.",
        "Это варианты исполнения, а не все обязательные этапы. "
        "Один START, управление у штатных владельцев.",
    ])
    return "\n".join(lines)


__all__=["preview_research_program"]
