"""Publish an accepted per-battery S01 model program in the ORIGINAL library.

Invoked only by the existing battery-specific Telegram programme browser.
It reads the original registry's current NORMAL/default manufacturer review,
uses the existing canonical Native NORMAL without numerical overrides and
immutably pins the existing reviewed D08 FINISH if actually required.

Publication is not START, admission, a physical safety check or a new owner.
"""
from __future__ import annotations

from dataclasses import dataclass

from pb_domain import ChargeIntent
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement, ManufacturerFinishReview,
)
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.charge.programs.native_recipe_draft_library import (
    NativeRecipeDraftLibrary,
)
from runtime.charge.programs.research_program_library import (
    ResearchProgramLibrary,
)
from runtime.charge.programs.research_program_schema import (
    pin_program_dependencies, validate_research_program,
)
from runtime.charge.programs.research_service_program_factory import (
    native_draft_name, service_program_id, source_backed_s01,
)


@dataclass(frozen=True)
class ServicePublication:
    status: str
    program_id: str | None = None
    version: int | None = None


def _approved_native_base(identity):
    from ui_support import profile_for_chemistry
    profile=profile_for_chemistry(identity.chemistry)
    if not profile:
        raise ValueError("no original normal charge profile for this chemistry")
    name="native_"+profile.lower().replace("/","_")+"_normal"
    recipe=get_native_recipe(name)
    if recipe.intent!="normal" or recipe.profile!=profile:
        raise ValueError("no original matching NORMAL owner")
    return name


def _ensure_default_draft(native, identity, base):
    """Pin only the original's default; never guess an electrical override."""
    name=native_draft_name(identity.battery_id)
    expected={
        "schema":1,"base_recipe_id":base,
        "execution_kind":"native_authority","overrides":{},
    }
    revisions=native.versions(name)
    if revisions:
        if revisions!=(1,) or native.load(name,1).as_document()!=expected:
            raise ValueError("managed S01 Native identity occupied by other method")
        return name,1,native.load(name,1)
    try:
        native.save(name,1,expected)
    except FileExistsError:
        # Another process may have published the SAME immutable source.
        if native.versions(name)!=(1,) or native.load(name,1).as_document()!=expected:
            raise
    return name,1,native.load(name,1)


async def publish_current_model_s01(catalog,battery_id: str) -> ServicePublication:
    """Idempotent, source-qualified publication when an actual review exists.

    Do not silently provide an unreviewed maker method, extra MIX/DESULF,
    guessed load-test voltage criterion or factory FINISH from chemistry.
    """
    from battery_registry import latest_service_review
    from runtime.charge.evidence.manufacturer_finish_review import (
        FinishRequirement,
    )
    if type(battery_id) is not str or not battery_id.strip():
        return ServicePublication("NO_BATTERY")
    review=await latest_service_review(
        battery_id,intent=ChargeIntent.NORMAL,recipe_scope="default")
    if (review is None or review.current is not True
            or review.identity.battery_id!=battery_id
            or review.intent is not ChargeIntent.NORMAL
            or review.recipe_scope!="default"
            or review.evidence.dangerous_defect is True):
        return ServicePublication("NO_CURRENT_NORMAL_REVIEW")
    model=review.evidence.manufacturer_finish_review
    if not isinstance(model,ManufacturerFinishReview) or not model.for_battery(
            review.identity):
        return ServicePublication("NO_EXACT_MODEL_METHOD")
    if (model.requirement is FinishRequirement.SEPARATE_FINISH_REQUIRED
            and model.program is None):
        return ServicePublication("NO_EXECUTABLE_MANUFACTURER_FINISH")
    base=_approved_native_base(review.identity)
    library=ResearchProgramLibrary(
        catalog.library,
        NativeRecipeDraftLibrary(
            catalog.library.root.parent/"native_recipe_drafts"),
    )
    draft_name,revision,draft=_ensure_default_draft(
        library.native,review.identity,base)
    program_id=service_program_id(battery_id)
    versions=library.versions(program_id)
    expected_next=(versions[-1]+1 if versions else 1)
    proposed=source_backed_s01(
        identity=review.identity,model=model,draft=draft,
        draft_name=draft_name,draft_version=revision,version=expected_next)
    if versions:
        previous=library.load(program_id,versions[-1],
                              verify_dependencies=False)
        # Compare the exact source and its immutable pinned dependencies;
        # avoid another revision on every browser refresh/reconnect.
        candidate={**proposed,"version":versions[-1]}
        canonical=pin_program_dependencies(
            candidate,library.steps,library.native)
        if canonical==previous:
            return ServicePublication("ALREADY_PUBLISHED",
                                      program_id,versions[-1])
    try:
        published=library.save(proposed)
    except FileExistsError:
        # A concurrent publisher may have won the atomic immutable write.
        # Treat that as success ONLY on exact pinned-document equality.
        latest=library.load(program_id,expected_next)
        canonical=pin_program_dependencies(proposed,library.steps,library.native)
        if latest!=canonical:
            raise
        return ServicePublication("ALREADY_PUBLISHED",
                                  program_id,expected_next)
    return ServicePublication(
        "PUBLISHED",published["id"],published["version"])


__all__=["ServicePublication","publish_current_model_s01"]
