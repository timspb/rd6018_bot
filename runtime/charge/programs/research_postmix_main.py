"""Original D18 physically completed Native MIX -> optional passive -> NORMAL.

Pure source review only. The existing Native recharge owner performs all SET/ON,
model endpoint, FINISH and physical OFF operations. No independent actuation.
"""
from __future__ import annotations

from collections.abc import Mapping


def postmix_main_stages(program, target_id):
    """The published graph must connect a reviewed MIX to a later NORMAL."""
    stages = program.get("stages") if isinstance(program, Mapping) else None
    if not isinstance(stages, list):
        return None
    from application.research_mix_existing_owner import reviewed_mix_pair
    pair = reviewed_mix_pair(program)
    if pair is None:
        return None
    mix = pair[1]
    ids = {s.get("id"): i for i, s in enumerate(stages)
           if isinstance(s, Mapping)}
    first, last = ids.get(mix["id"]), ids.get(target_id)
    if (first is None or last is None or last <= first
            or stages[last].get("operation") != "native"):
        return None
    between = stages[first + 1:last]
    if any(s.get("operation") not in ("rest", "analysis", "manual")
           for s in between):
        return None
    chain = [mix, *between, stages[last]]
    if any(not any(edge.get("to") == right["id"]
                   for edge in left.get("transitions", ()))
           for left, right in zip(chain, chain[1:])):
        return None
    return tuple(chain[:-1])


def original_postmix_main_boundary(program, history, target_id, *,
                                   session_id, method_reviews):
    """Return original MIX event only after the actual D18 physical OFF."""
    stages = postmix_main_stages(program, target_id)
    if not stages or not isinstance(history, (tuple, list)) or not history:
        return None
    if not isinstance(method_reviews, (tuple, list)):
        return None
    reviews = {item.get("stage_id"): item for item in method_reviews
               if isinstance(item, Mapping)}
    target = reviews.get(target_id)
    from application.research_mix_existing_owner import reviewed_mix_pair
    pair = reviewed_mix_pair(program)
    recovery = reviews.get(pair[0]["id"])
    if (not isinstance(target, Mapping) or target.get("intent") != "normal"
            or target.get("battery_id") != program.get("battery_id")
            or not isinstance(recovery, Mapping)
            or recovery.get("intent") not in ("recovery", "conditioning")
            or recovery.get("battery_id") != program.get("battery_id")):
        return None
    mix_id = stages[0]["id"]
    pos = next((i for i in range(len(history) - 1, -1, -1)
                if isinstance(history[i], Mapping)
                and history[i].get("stage") == mix_id), None)
    if pos is None:
        return None
    trace = history[pos:]
    if len(trace) != len(stages):
        return None
    first = trace[0]
    result = first.get("observed")
    result = result.get("model_mix") if isinstance(result, Mapping) else None
    if (first.get("outcome") != "COMPLETED"
            or first.get("visit") != 1
            or not isinstance(result, Mapping)
            or result.get("session_id") != session_id
            or result.get("battery_id") != program["battery_id"]
            or result.get("mix_stage_id") != mix_id
            or result.get("native_stage_id") != pair[0]["id"]
            or not isinstance(result.get("independent_mix_off_witness"), str)
            or not result["independent_mix_off_witness"].startswith(
                "execution-port-off:")):
        return None
    from runtime.charge.programs.research_postload_passive import (
        original_postload_passive_visit,
    )
    prior = first
    visited = {}
    for event, stage in zip(trace[1:], stages[1:]):
        if not isinstance(event, Mapping):
            return None
        stage_id = stage["id"]
        count = visited.get(stage_id, 0) + 1
        if (event.get("stage") != stage_id
                or event.get("visit") != count
                or count > stage["max_visits"]
                or event.get("outcome") not in (
                    "COMPLETED", "GOAL_REACHED", "PLANNED_DOSE")
                or prior.get("next_stage") != stage_id
                or not original_postload_passive_visit(
                    event, stage=stage, visit=count, session_id=session_id,
                    battery_id=program["battery_id"])):
            return None
        visited[stage_id] = count
        prior = event
    return first if trace[-1].get("next_stage") == target_id else None


__all__ = ["postmix_main_stages", "original_postmix_main_boundary"]
