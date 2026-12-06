"""Publish independently reviewed R02 original Step recovery methods.

The registry is authoritative; its latest immutable review per named Step scope
determines candidate applicability. The same canonical recipe libraries,
budgeted original owner and START admission are reused without a new writer,
hardware command, static voltage policy or synthetic scientific method.
"""
from __future__ import annotations

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview
from runtime.charge.programs.native_recipe_draft_library import (
    NativeRecipeDraftLibrary,
)
from runtime.charge.programs.research_program_library import (
    ResearchProgramLibrary,
)
from runtime.charge.programs.research_program_schema import (
    pin_program_dependencies,
)
from runtime.charge.programs.research_reviewed_recovery_factory import (
    source_backed_r02,
)
from application.research_desulf_existing_owner import (
    OriginalDesulfBudgetSource,
)
from application.research_service_program_publisher import ServicePublication


async def _step_scopes_for_battery(battery_id: str) -> tuple[str,...]:
    """Original registry query, not an additional database or review author."""
    from database import get_db
    db=await get_db()
    async with db.execute(
        "SELECT DISTINCT recipe_scope FROM battery_service_reviews "
        "WHERE battery_id=? AND intent=? AND recipe_scope LIKE 'step:%' "
        "ORDER BY recipe_scope",
        (battery_id,ChargeIntent.RECOVERY.value),
    ) as rows:
        result=await rows.fetchall()
    # Row access must support both named rows and sqlite's tuple rows.
    return tuple((row[0] for row in result))


async def publish_current_recovery_r02(app,battery_id: str
                                       ) -> tuple[ServicePublication,...]:
    """Publish all eligible exact Step scopes, not just most recent overall.

    A backed budget source must actually be installed to offer an executable
    route; the original owning START rechecks identity, budget, source-port
    binding, physical containment and OFF proofs at time of use.
    """
    if type(battery_id) is not str or not battery_id.strip():
        return ()
    source=getattr(app,"_research_desulf_budget_source",None)
    if (not isinstance(source,OriginalDesulfBudgetSource)
            or source.port is None or not callable(source.prepare)):
        return ()
    catalog=getattr(app,"_user_recipe_catalog",None)
    if catalog is None:
        return ()
    from battery_registry import latest_service_review
    library=ResearchProgramLibrary(
        catalog.library,
        NativeRecipeDraftLibrary(
            catalog.library.root.parent/"native_recipe_drafts"),
    )
    result=[]
    for scope in await _step_scopes_for_battery(battery_id):
        # A stale or hazardous latest revision suppresses this scope instead
        # of falling back to an older once-approved review.
        review=await latest_service_review(
            battery_id,intent=ChargeIntent.RECOVERY,recipe_scope=scope)
        if (review is None or review.current is not True
                or review.intent is not ChargeIntent.RECOVERY
                or review.identity.battery_id!=battery_id
                or review.recipe_scope!=scope
                or review.evidence.dangerous_defect is not False
                or review.evidence.assess(review.identity,review.intent)
                    is not RecoveryReview.CANDIDATE_REVIEWED):
            continue
        # R01 is a distinct additional-CV method with a mandatory
        # post-NORMAL functional gate. Never advertise that same review as
        # an unconditional standalone R02 recovery.
        from runtime.charge.programs.research_r01_identity import (
            is_reviewed_r01,
        )
        if is_reviewed_r01(review.evidence):
            continue
        parts=scope.split(":")
        if (len(parts)!=3 or parts[0]!="step"
                or not parts[1] or not parts[2].isdecimal()
                or str(int(parts[2]))!=parts[2]):
            continue
        name,version=parts[1],int(parts[2])
        try:
            recipe=catalog.library.load(name,version)
            # Reuse the ORIGINAL Step budget's full read-only structural
            # source check, including all SET phases, manufacturer envelope,
            # digest, reviewed U/I limits and terminal OFF topology. This
            # catalogue-only identity is NEVER an executable session.
            from runtime.charge.strategy.recovery_budget_ledger import (
                BudgetIdentity,
            )
            from runtime.charge.evidence.service_assessment import (
                SessionServiceReview,
            )
            from application.recovery_budget_binding import (
                check_budget_binding,
            )
            budget=review.evidence.reviewed_budget
            if budget is None:
                continue
            identity=BudgetIdentity(
                "catalog-review-only-no-start",battery_id,
                review.review_id,scope,recipe.digest)
            evidence=SessionServiceReview(
                review.review_id,identity.session_id,battery_id,
                review.intent.value,scope)
            structural=await check_budget_binding(
                budget.bind(identity),session_review=evidence,
                selected_recipe=recipe,selected_native=None)
            if not structural.valid:
                continue
            program_id=source_backed_r02(
                review=review,recipe=recipe,version=1)["id"]
            versions=library.versions(program_id)
            next_version=versions[-1]+1 if versions else 1
            proposed=source_backed_r02(
                review=review,recipe=recipe,version=next_version)
            if versions:
                previous=library.load(program_id,versions[-1],
                                      verify_dependencies=False)
                canonical=pin_program_dependencies(
                    {**proposed,"version":versions[-1]},
                    library.steps,library.native)
                if previous==canonical:
                    result.append(ServicePublication(
                        "ALREADY_PUBLISHED",program_id,versions[-1]))
                    continue
            try:
                written=library.save(proposed)
            except FileExistsError:
                written=library.load(program_id,next_version)
                expected=pin_program_dependencies(
                    proposed,library.steps,library.native)
                if written!=expected:
                    raise
            result.append(ServicePublication(
                "PUBLISHED",written["id"],written["version"]))
        except (ValueError,TypeError,KeyError,OSError):
            # One inapplicable scope must not hide an unrelated, separately
            # approved recovery or the original routine programme.
            continue
    return tuple(result)


__all__=["publish_current_recovery_r02"]
