"""Publish independently identified R01 programmes via original libraries.

A current exact-battery S01 NORMAL and an explicitly R01-qualified Step review
are both necessary. Catalog publication never grants physical admission.
"""
from __future__ import annotations

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    RecoveryReview, SessionServiceReview,
)
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.research_program_schema import pin_program_dependencies
from runtime.charge.programs.research_r01_service_factory import source_backed_r01
from runtime.charge.programs.research_r01_identity import is_reviewed_r01
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
from application.recovery_budget_binding import check_budget_binding
from application.research_desulf_existing_owner import OriginalDesulfBudgetSource
from application.research_reviewed_recovery_publisher import _step_scopes_for_battery
from application.research_service_program_publisher import ServicePublication


async def publish_current_recovery_r01(app,battery_id: str,
                                       model_publication: ServicePublication
                                       ) -> tuple[ServicePublication,...]:
    if type(battery_id) is not str or not battery_id.strip():
        return ()
    source=getattr(app,"_research_desulf_budget_source",None)
    catalog=getattr(app,"_user_recipe_catalog",None)
    if (catalog is None or not isinstance(source,OriginalDesulfBudgetSource)
            or source.port is None or not callable(source.prepare)
            or model_publication.program_id is None
            or model_publication.version is None):
        return ()
    from battery_registry import latest_service_review
    library=ResearchProgramLibrary(
        catalog.library,NativeRecipeDraftLibrary(
            catalog.library.root.parent/"native_recipe_drafts"))
    try:
        model=library.load(model_publication.program_id,
                           model_publication.version)
    except (ValueError,TypeError,KeyError,OSError):
        return ()
    results=[]
    for scope in await _step_scopes_for_battery(battery_id):
        try:
            review=await latest_service_review(
                battery_id,intent=ChargeIntent.RECOVERY,recipe_scope=scope)
            if (review is None or review.current is not True
                    or review.identity.battery_id!=battery_id
                    or review.intent is not ChargeIntent.RECOVERY
                    or review.recipe_scope!=scope
                    or review.evidence.dangerous_defect is not False
                    or review.evidence.assess(review.identity,review.intent)
                       is not RecoveryReview.CANDIDATE_REVIEWED):
                continue
            # Explicit classification from the independent reviewed source.
            # A generic Step (R02) cannot be rebranded as R01 by its curve.
            evidence=review.evidence
            if not is_reviewed_r01(evidence):
                continue
            parts=scope.split(":")
            if (len(parts)!=3 or parts[0]!="step"
                    or not parts[2].isdecimal()
                    or str(int(parts[2]))!=parts[2]):
                continue
            recipe=catalog.library.load(parts[1],int(parts[2]))
            budget=evidence.reviewed_budget
            if (budget is None or budget.mixed is not None
                    or budget.recipe_digest!=recipe.digest):
                continue
            identity=BudgetIdentity(
                "r01-catalog-check",battery_id,review.review_id,scope,recipe.digest)
            bound=SessionServiceReview(
                review.review_id,identity.session_id,battery_id,
                "recovery",scope)
            structural=await check_budget_binding(
                budget.bind(identity),session_review=bound,
                selected_recipe=recipe,selected_native=None)
            if not structural.valid:
                continue
            proposed=source_backed_r01(
                review=review,recipe=recipe,model_program=model,version=1)
            program_id=proposed["id"]
            versions=library.versions(program_id)
            next_version=versions[-1]+1 if versions else 1
            proposed["version"]=next_version
            if versions:
                previous=library.load(program_id,versions[-1],
                                      verify_dependencies=False)
                canonical=pin_program_dependencies(
                    {**proposed,"version":versions[-1]},
                    library.steps,library.native)
                if previous==canonical:
                    results.append(ServicePublication(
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
            results.append(ServicePublication(
                "PUBLISHED",written["id"],written["version"]))
        except (ValueError,TypeError,KeyError,OSError):
            continue
    return tuple(results)


__all__=["publish_current_recovery_r01"]
