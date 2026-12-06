"""Original source-backed Native MIX programme; D18 orchestrates, never actuates.

No chemical-specific electrical workpoint is invented here. The original
Native recovery owner and its established MIX strategy make those decisions.
"""
from __future__ import annotations

from hashlib import sha256

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.charge.strategy.main_variables import MAIN_FALLBACK_HOURS
from runtime.charge.strategy.mix_variables import mix_max_active_hours


def mix_program_id(battery_id: str, intent: ChargeIntent,
                   review_id: int) -> str:
    if type(battery_id) is not str or not battery_id.strip():
        raise ValueError("registered battery required")
    if intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING) or type(review_id) is not int or review_id<1:
        raise ValueError("reviewed original MIX method required")
    # New independent evidence never silently retains an old programme
    # selection token. The original START still checks that current review.
    return ("M01_reviewed_mix_" if intent is ChargeIntent.RECOVERY
            else "M02_reviewed_mix_")+sha256(
        (battery_id+"\x00"+str(review_id)).encode("utf-8")).hexdigest()[:20]


def mix_draft_name(battery_id: str, intent: ChargeIntent = ChargeIntent.RECOVERY) -> str:
    if type(battery_id) is not str or not battery_id.strip():
        raise ValueError("registered battery required")
    if intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING):
        raise ValueError("reviewed original MIX intent required")
    return ("m01_recovery_" if intent is ChargeIntent.RECOVERY
            else "m01_conditioning_")+sha256(
        battery_id.encode("utf-8")).hexdigest()[:20]


def source_backed_mix(*,review,draft,draft_name: str,
                      draft_version: int,version: int) -> dict:
    if (review is None or review.current is not True
            or review.intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING)
            or review.recipe_scope!="default"
            or review.evidence.assess(review.identity,review.intent)
                is not RecoveryReview.CANDIDATE_REVIEWED
            or review.evidence.dangerous_defect is not False
            or type(version) is not int or version<1
            or type(draft_version) is not int or draft_version<1):
        raise ValueError("independent exact-battery MIX recovery review required")
    from runtime.charge.evidence.service_assessment import MixObjective
    from ui_support import profile_for_chemistry
    profile=profile_for_chemistry(review.identity.chemistry)
    objective=review.evidence.mix_objective
    if (not isinstance(objective,MixObjective)
            or not objective.established_for(profile)
            or not review.identity.model.strip()
            or not review.identity.manufacturer.strip()):
        raise ValueError("independent flooded MIX purpose not qualified")
    original=get_native_recipe(draft.base_recipe_id)
    if (original.intent!=review.intent.value or original.profile!=profile
            or draft.overrides):
        raise ValueError("original default Native RECOVERY owner required")
    active_hours=mix_max_active_hours(profile)
    if active_hours is None or active_hours<=0:
        raise ValueError("original MIX duration source unavailable")
    # D18 stage timeout is an upper traversal budget. Original Native MIX
    # fallback and physical safety limits are separately authoritative.
    native_upper_s=(float(MAIN_FALLBACK_HOURS.default)+active_hours+2.)*3600.
    stages=[
        {"id":"diagnose","operation":"diagnostics",
         "limits":{"max_s":60.}},
        {"id":"native_main","operation":"native",
         "recipe":{"name":draft_name,"version":draft_version},
         "limits":{"max_s":native_upper_s}},
        {"id":"reviewed_mix","operation":"mix",
         "method_reference":original.recipe_id,
         "method_profile":{"kind":"native","document":{
             "name":draft_name,"version":draft_version}},
         "limits":{"max_s":60.}},
        {"id":"rest","operation":"rest",
         "working_s":2.,"limits":{"max_s":60.}},
        {"id":"post_mix_review","operation":"analysis",
         "working_s":1.,"limits":{"max_s":60.},
         "method_profile":{"kind":"function","document":{
             "treatment_stage_id":"reviewed_mix",
             "review_scope":"function:after_mix"}}},
        {"id":"disposition","operation":"disposition",
         "limits":{"max_s":60.}},
    ]
    return {
        "id":mix_program_id(review.identity.battery_id,review.intent,
                            review.review_id),
        "version":version,"battery_id":review.identity.battery_id,
        "purpose":"recovery",
        "limits":{"max_total_s":native_upper_s+300.,
                  "max_transitions":len(stages)+2},
        "stages":stages,
    }


__all__=["mix_program_id","mix_draft_name","source_backed_mix"]
