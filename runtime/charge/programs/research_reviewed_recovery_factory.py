"""D34.34: exact-battery independently reviewed ORIGINAL Step recovery.

An approved, budgeted original Step recipe can be advertised as an R02
recovery method without a JSON composition author. The review establishes
documented need and source; physical enable still belongs exclusively to
the original START, R18/OFF, ExecutionPort and Step budget owner.
"""
from __future__ import annotations

from hashlib import sha256

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview
from runtime.charge.programs.recipe_preflight import inspect_recipe


# Passive traversal bound, not a medical/electrochemical threshold or a rest
# method. The method budget itself remains the single original source.
_PASSIVE_VISIT_S=60.0


def recovery_program_id(battery_id: str, scope: str) -> str:
    if (type(battery_id) is not str or not battery_id.strip()
            or type(scope) is not str or not scope.strip()):
        raise ValueError("exact original battery/Step scope required")
    digest=sha256((battery_id+"\x00"+scope).encode("utf-8")).hexdigest()
    return "R02_reviewed_step_"+digest[:20]


def source_backed_r02(*, review, recipe, version: int) -> dict:
    """Create ONE original reviewed treatment, no artificial MAIN/C20/MIX.

    Follow-up charge need remains a separate D11 decision. In particular,
    DESULF is never evidence of a complete ordinary charge or recovered Ah.
    """
    if (review is None or review.current is not True
            or review.intent is not ChargeIntent.RECOVERY
            or review.evidence.assess(review.identity,review.intent)
                is not RecoveryReview.CANDIDATE_REVIEWED
            or review.evidence.dangerous_defect is not False
            or type(version) is not int or version < 1):
        raise ValueError("independently reviewed recovery needed")
    budget=review.evidence.reviewed_budget
    if budget is None or budget.mixed is not None:
        raise ValueError("independent original Step budget required")
    if (budget.recipe_digest != recipe.digest
            or not review.evidence.method_reference.strip()
            or not review.recipe_scope.startswith("step:")
            or review.recipe_scope!=f"step:{recipe.recipe_id}:{recipe.version}"
            or not inspect_recipe(recipe).admissible_structure
            or recipe.draft_only
            or not recipe.steps or recipe.steps[-1]["action"]!="off"
            or not any(step["action"]=="set" for step in recipe.steps)):
        raise ValueError("current reviewed Step revision/physical OFF mismatch")
    # This is the original operator-reviewed upper wall budget, NOT a new
    # estimate derived from the recipe's nominal after_seconds values.
    max_wall_s=float(budget.program.max_wall_s)
    if max_wall_s<=0:
        raise ValueError("original method maximum wall budget missing")
    stages=[
        {"id":"diagnose","operation":"diagnostics",
         "limits":{"max_s":_PASSIVE_VISIT_S}},
        {"id":"reviewed_desulf","operation":"desulf",
         "method_reference":review.evidence.method_reference,
         "method_profile":{
             "kind":"step",
             "document":{"name":recipe.recipe_id,"version":recipe.version},
         },
         "limits":{"max_s":max_wall_s}},
        {"id":"disposition","operation":"disposition",
         "limits":{"max_s":_PASSIVE_VISIT_S}},
    ]
    return {
        "id":recovery_program_id(review.identity.battery_id,review.recipe_scope),
        "version":version,"battery_id":review.identity.battery_id,
        "purpose":"recovery",
        "limits":{"max_total_s":max_wall_s+2*_PASSIVE_VISIT_S,
                  "max_transitions":len(stages)+2},
        "stages":stages,
    }


__all__=["recovery_program_id","source_backed_r02"]
