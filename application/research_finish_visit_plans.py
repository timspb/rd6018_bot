"""Original manufacturer's FINISH continuation for each model charge visit.

This is a nonenergizing binding of the *existing* D08 FINISH owner.
Every visit has a distinct durable Step runner/journal, physical MAIN OFF,
separately armed/cleared edge watchdog and final Native R18 OFF. The model
and battery review remain pinned by the one original START.
"""
from __future__ import annotations

from dataclasses import dataclass,replace

from application.main_finish_continuation import ModelFinishContinuation
from application.research_finish_existing_owner import reviewed_finish_pairs


@dataclass(frozen=True)
class FinishVisitPlans:
    by_native_id:tuple

    def for_native(self,stage_id):
        return next((plan for name,plan in self.by_native_id if name==stage_id),None)


def bind_original_finish_visit_plans(program,original):
    pairs=reviewed_finish_pairs(program)
    if not pairs:
        return None
    if not isinstance(original,ModelFinishContinuation):
        raise ValueError("model FINISH original physical owner unavailable")
    first_native=pairs[0][0]["id"]
    mapping={}
    for native,finish in pairs:
        if native["id"]==first_native:
            bound=original
        else:
            # Distinct journals prevent a physically completed first FINISH
            # from impersonating a pending/later stage in the same trace.
            # Immutable exact-method recipe/edge envelope is the same; the
            # original D08 pre-SET revalidation still checks fresh physics.
            stem=f"model_finish_{native['id']}_{finish['id']}"
            bound=replace(original,
                state_path=original.state_path.with_name(stem+"_runner.json"),
                journal_path=original.journal_path.with_name(stem+"_events.jsonl"))
        if (bound.state_path.exists() or bound.journal_path.exists()
                or bound.review.evidence_reference!=finish["method_reference"]):
            raise ValueError("model FINISH visit journal or method not unique")
        mapping[native["id"]]=bound
    return FinishVisitPlans(tuple(mapping.items()))


__all__=["FinishVisitPlans","bind_original_finish_visit_plans"]
