"""Publish independently reviewed Native MIX into the ORIGINAL D34 library.

This is a catalogue writer only. START's original Native/MIX owner must
independently re-admit the current battery, method and physical source.
"""
from __future__ import annotations

from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.research_program_schema import pin_program_dependencies
from runtime.charge.programs.research_mix_service_factory import (
    mix_program_id,mix_draft_name,source_backed_mix,
)
from application.research_service_program_publisher import ServicePublication


def _original_native_draft(native,identity,intent: ChargeIntent):
    from ui_support import profile_for_chemistry
    profile=profile_for_chemistry(identity.chemistry)
    if not profile:
        raise ValueError("no original mix-capable chemistry")
    base="native_"+profile.lower().replace("/","_")+"_"+intent.value
    original=get_native_recipe(base)
    if original.intent!=intent.value or original.profile!=profile:
        raise ValueError("no matching original RECOVERY native owner")
    name=mix_draft_name(identity.battery_id,intent)
    expected={
        "schema":1,"base_recipe_id":base,
        "execution_kind":"native_authority","overrides":{},
    }
    revisions=native.versions(name)
    if revisions:
        if revisions!=(1,) or native.load(name,1).as_document()!=expected:
            raise ValueError("managed MIX Native identity occupied")
        return name,1,native.load(name,1)
    try:
        native.save(name,1,expected)
    except FileExistsError:
        if native.versions(name)!=(1,) or native.load(name,1).as_document()!=expected:
            raise
    return name,1,native.load(name,1)


async def publish_current_mix(catalog,battery_id: str,
                              intent: ChargeIntent) -> ServicePublication:
    """Only original default-scope, exact-battery independently reviewed MIX."""
    if (type(battery_id) is not str or not battery_id.strip()
            or intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING)):
        return ServicePublication("NO_BATTERY_OR_INTENT")
    from battery_registry import latest_service_review
    from runtime.charge.evidence.service_assessment import RecoveryReview,MixObjective
    review=await latest_service_review(
        battery_id,intent=intent,recipe_scope="default")
    if (review is None or review.current is not True
            or review.identity.battery_id!=battery_id
            or review.intent is not intent
            or review.recipe_scope!="default"
            or review.evidence.dangerous_defect is not False
            or review.evidence.assess(review.identity,review.intent)
                is not RecoveryReview.CANDIDATE_REVIEWED
            or not isinstance(review.evidence.mix_objective,MixObjective)):
        return ServicePublication("NO_REVIEWED_MIX")
    # Validate scientific applicability BEFORE creating persistent draft.
    from ui_support import profile_for_chemistry
    profile=profile_for_chemistry(review.identity.chemistry)
    if not profile or not review.evidence.mix_objective.established_for(profile):
        return ServicePublication("NO_APPLICABLE_MIX")
    lib=ResearchProgramLibrary(
        catalog.library,NativeRecipeDraftLibrary(
            catalog.library.root.parent/"native_recipe_drafts"))
    draft_name,revision,draft=_original_native_draft(lib.native,review.identity,intent)
    program_id=mix_program_id(battery_id,intent,review.review_id)
    versions=lib.versions(program_id)
    next_revision=versions[-1]+1 if versions else 1
    proposed=source_backed_mix(
        review=review,draft=draft,draft_name=draft_name,
        draft_version=revision,version=next_revision)
    if versions:
        previous=lib.load(program_id,versions[-1],verify_dependencies=False)
        canonical=pin_program_dependencies(
            {**proposed,"version":versions[-1]},lib.steps,lib.native)
        if canonical==previous:
            return ServicePublication("ALREADY_PUBLISHED",
                                      program_id,versions[-1])
    try:
        stored=lib.save(proposed)
    except FileExistsError:
        stored=lib.load(program_id,next_revision)
        canonical=pin_program_dependencies(proposed,lib.steps,lib.native)
        if stored!=canonical:
            raise
    return ServicePublication("PUBLISHED",stored["id"],stored["version"])


async def publish_current_recovery_mix(catalog,battery_id: str) -> ServicePublication:
    return await publish_current_mix(catalog,battery_id,ChargeIntent.RECOVERY)


__all__=["publish_current_mix","publish_current_recovery_mix"]
