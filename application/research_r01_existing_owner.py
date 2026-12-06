"""R01 bounded additional-CV recovery on the original reviewed Step owner.

R01 is the NIR catalogue's independently justified post-NORMAL additional
limited CV. It is not DESULF, MIX, ordinary FINISH or proof of recovery.
The existing Step recipe, review registry, ledger and ExecutionPort own all
hardware operations; this module only identifies and preflights their
immutable, battery-specific source.
"""
from __future__ import annotations

from collections.abc import Mapping
from pb_domain import ChargeIntent


def is_r01_step(stage)->bool:
    return (isinstance(stage,Mapping)
            and stage.get("operation")=="step"
            and stage.get("recovery_method")=="R01")


def reviewed_r01_stages(program):
    return tuple(s for s in program["stages"] if is_r01_step(s))


async def preflight_original_research_r01(*,app,port,program,method_reviews):
    """Reuse physically qualified original Step budget source for every R01."""
    stages=reviewed_r01_stages(program)
    if not stages:
        return None
    from application.research_desulf_existing_owner import (
        OriginalDesulfBudgetSource,
    )
    from battery_registry import latest_service_review
    from runtime.charge.evidence.service_assessment import (
        RecoveryReview,SessionServiceReview,
    )
    from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
    from application.recovery_budget_binding import check_budget_binding
    from runtime.charge.programs.recipe_preflight import inspect_recipe

    source=getattr(app,"_research_desulf_budget_source",None)
    if (not isinstance(source,OriginalDesulfBudgetSource)
            or source.port is not port or not callable(source.prepare)):
        raise ValueError("R01 original physical budget source not installed")
    for stage in stages:
        chosen=next((x for x in method_reviews
                     if x.stage_id==stage["id"]),None)
        if chosen is None or chosen.intent!="recovery":
            raise ValueError("R01 exact independent method review absent")
        review=await latest_service_review(
            program["battery_id"],intent=ChargeIntent.RECOVERY,
            recipe_scope=chosen.scope)
        bound=program["bindings"][stage["id"]]
        recipe=app._user_recipe_catalog.library.load(
            stage["recipe"]["name"],stage["recipe"]["version"])
        budget=getattr(getattr(review,"evidence",None),"reviewed_budget",None)
        if (review is None or not review.current
                or review.review_id!=chosen.review_id
                or review.recipe_scope!=chosen.scope
                or review.evidence.method_reference!=stage["method_reference"]
                or review.evidence.assess(review.identity,review.intent)
                   is not RecoveryReview.CANDIDATE_REVIEWED
                or budget is None or budget.mixed is not None
                or budget.recipe_digest!=recipe.digest
                or bound.get("digest")!=recipe.digest
                or not inspect_recipe(recipe).admissible_structure
                or not recipe.steps or recipe.steps[-1]["action"]!="off"
                or not any(s["action"]=="set" and
                           "current_lte" in s["until"] and
                           "timeout_seconds" in s
                           for s in recipe.steps)):
            raise ValueError("R01 requires exact bounded current-tail CV recipe")
        # A prescribed current endpoint never replaces hardware time/Ah/Wh
        # limits or physical containment. Every phase is checked by the
        # ORIGINAL recovery budget owner, without new admission state.
        identity=BudgetIdentity(
            "r01-source-preflight",program["battery_id"],
            review.review_id,chosen.scope,recipe.digest)
        local=SessionServiceReview(
            review.review_id,identity.session_id,program["battery_id"],
            "recovery",chosen.scope)
        checked=await check_budget_binding(
            budget.bind(identity),session_review=local,
            selected_recipe=recipe,selected_native=None)
        if not checked.valid:
            raise ValueError("R01 physical Step budget: "+checked.reason)
        for instruction in recipe.steps:
            if instruction["action"]!="set":
                continue
            bounds=stage["limits"]
            if (instruction["params"]["voltage_v"]>
                    bounds.get("voltage_v",float("inf"))
                    or instruction["params"]["current_a"]>
                    bounds.get("current_a",float("inf"))):
                raise ValueError("R01 reviewed physical workpoint exceeded")
    return source


__all__=["is_r01_step","reviewed_r01_stages",
         "preflight_original_research_r01"]
