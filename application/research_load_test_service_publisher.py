"""D34.45 original D18 LOAD_TEST automatic picker, only with installed source.

The exact reviewed physical method and tested-use threshold must come from the
existing paired discharge owner. No separate method DB or new execution port.
"""
from __future__ import annotations

from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.research_program_schema import pin_program_dependencies
from runtime.charge.programs.research_load_test_service_factory import (
    ReviewedLoadTestMethod,source_backed_load_test,load_test_program_id,
)
from application.research_service_program_publisher import (
    ServicePublication,publish_current_model_s01,
)


async def publish_current_load_test(app,battery_id:str,
                                    model_publication:ServicePublication):
    """Offer S02 only if original D18 owner has a qualified selected method.

    The provider is the ORIGINAL installed owner. A virtual test can supply
    synthetic acceptance; no built-in physical A1–A7 affirmation exists.
    """
    if (type(battery_id) is not str or not battery_id.strip()
            or model_publication.program_id is None
            or model_publication.version is None):
        return ServicePublication("NO_CURRENT_MODEL")
    owner=getattr(app,"_research_discharge_owner",None)
    provider=getattr(owner,"reviewed_load_test_method",None)
    if (owner is None or getattr(owner,"port",None)
            is not getattr(app,"execution_port",None)
            or getattr(owner,"physical_acceptance_proven",False) is not True
            or not callable(provider)):
        return ServicePublication("NO_ACCEPTED_D18_LOAD_OWNER")
    current=await publish_current_model_s01(
        app._user_recipe_catalog,battery_id)
    if ((current.program_id,current.version)!=
            (model_publication.program_id,model_publication.version)):
        return ServicePublication("MODEL_CHANGED")
    try:
        source=provider(battery_id)
        if hasattr(source,"__await__"):
            source=await source
    except (ValueError,TypeError,OSError):
        return ServicePublication("NO_INDEPENDENT_LOAD_METHOD")
    if not isinstance(source,ReviewedLoadTestMethod):
        return ServicePublication("NO_INDEPENDENT_LOAD_METHOD")
    library=ResearchProgramLibrary(
        app._user_recipe_catalog.library,
        NativeRecipeDraftLibrary(
            app._user_recipe_catalog.library.root.parent/"native_recipe_drafts"))
    model=library.load(model_publication.program_id,model_publication.version)
    program_id=load_test_program_id(battery_id,model,source)
    versions=library.versions(program_id)
    revision=versions[-1]+1 if versions else 1
    proposed=source_backed_load_test(
        model_program=model,method=source,version=revision)
    if versions:
        previous=library.load(program_id,versions[-1],verify_dependencies=False)
        canonical=pin_program_dependencies(
            {**proposed,"version":versions[-1]},library.steps,library.native)
        if previous==canonical:
            return ServicePublication(
                "ALREADY_PUBLISHED",program_id,versions[-1])
    try:
        stored=library.save(proposed)
    except FileExistsError:
        stored=library.load(program_id,revision)
        if stored!=pin_program_dependencies(
                proposed,library.steps,library.native):
            raise
    return ServicePublication("PUBLISHED",stored["id"],stored["version"])


__all__=["publish_current_load_test"]
