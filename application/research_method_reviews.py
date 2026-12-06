"""D34.19 immutable per-method review, separate from ONE original D18 START.

No new registry writer, command owner, scheduler or independent session.
A method is a previously reviewed battery-specific registry row under its
OWN intent/scope. Its newest revision must remain current for that scope.
"""
from __future__ import annotations

from dataclasses import dataclass,asdict
from collections.abc import Mapping

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview


@dataclass(frozen=True)
class MethodReviewBinding:
    stage_id: str
    review_id: int
    battery_id: str
    intent: str
    scope: str
    method_reference: str
    method_digest: str

    def __post_init__(self):
        if (type(self.review_id) is not int or self.review_id<=0
                or self.intent not in ("normal","recovery","conditioning")
                or any(not isinstance(x,str) or not x.strip()
                       for x in (self.stage_id,self.battery_id,self.scope,
                                 self.method_reference,self.method_digest))):
            raise ValueError("invalid original reviewed method binding")

    def to_document(self):
        return asdict(self)


def stage_method_review(record,*,stage,program):
    if record is None or record.current is not True:
        raise ValueError("original method review unavailable/current battery changed")
    if record.identity.battery_id!=program["battery_id"]:
        raise ValueError("original method battery changed")
    operation=stage["operation"]
    from application.research_r01_existing_owner import is_r01_step
    r01=is_r01_step(stage)
    if operation=="desulf" or r01:
        scope=f"step:{stage['method_profile']['document']['name']}:"+str(
            stage["method_profile"]["document"]["version"])
        binding=program["bindings"][stage["id"]]
        digest=binding["digest"]
        if (record.intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING)
                or (r01 and record.intent is not ChargeIntent.RECOVERY)
                or record.recipe_scope!=scope
                or record.evidence.method_reference!=stage["method_reference"]
                or record.evidence.reviewed_budget is None
                or record.evidence.reviewed_budget.recipe_digest!=digest
                or record.evidence.assess(record.identity,record.intent)
                   is not RecoveryReview.CANDIDATE_REVIEWED):
            raise ValueError("DESULF original independent method review mismatch")
        method=stage["method_reference"]
    elif operation=="native":
        bound=program["bindings"][stage["id"]]
        scope="default"
        from hashlib import sha256
        import json
        draft=bound["document"]
        if (bound.get("kind")!="native"
                or not isinstance(draft,Mapping)
                or not isinstance(draft.get("base_recipe_id"),str)
                or not draft["base_recipe_id"]):
            raise ValueError("independently reviewed NORMAL Native source missing")
        method=draft["base_recipe_id"]
        digest=sha256(json.dumps(bound,sort_keys=True,allow_nan=False).encode(
            "utf-8")).hexdigest()
        from runtime.charge.programs.native_recipe_catalog import (
            get_native_recipe,
        )
        from application.research_mix_existing_owner import reviewed_mix_pair
        original=get_native_recipe(method)
        mix=reviewed_mix_pair(program)
        is_mix_owner=(mix is not None and mix[0]["id"]==stage["id"])
        from runtime.charge.evidence.service_assessment import MixObjective
        if (record.intent.value!=original.intent
                or record.recipe_scope!=scope
                or record.evidence.dangerous_defect is True
                or (is_mix_owner and (
                    record.intent not in (
                        ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING)
                    or not isinstance(record.evidence.mix_objective,MixObjective)
                    or not record.evidence.mix_objective.established_for(
                        original.profile)))
                or (not is_mix_owner and
                    record.intent is not ChargeIntent.NORMAL)):
            raise ValueError("Native original independent method review mismatch")
    else:
        raise ValueError("unsupported stage method review type")
    return MethodReviewBinding(
        stage["id"],record.review_id,record.identity.battery_id,
        record.intent.value,scope,method,digest)


async def select_original_method_reviews(program,*,profile,capacity_ah):
    """Read immutable approved rows BEFORE first physical ON; no auto consent."""
    from battery_registry import latest_service_review
    from application.recipe_policy import chemistry_for_profile
    from application.research_desulf_existing_owner import reviewed_desulf_stage
    from application.research_mix_existing_owner import reviewed_mix_pair
    mix=reviewed_mix_pair(program)
    from application.research_r01_existing_owner import (
        is_r01_step,reviewed_r01_stages,
    )
    if (reviewed_desulf_stage(program) is None and mix is None
            and not reviewed_r01_stages(program)):
        return ()
    from runtime.charge.programs.native_recipe_catalog import get_native_recipe
    stages=program["stages"]
    chosen=[]
    for stage in stages:
        if stage["operation"] not in ("desulf","native") and not is_r01_step(stage):
            continue
        intent=(ChargeIntent.RECOVERY if stage["operation"]=="desulf" or is_r01_step(stage)
                else ChargeIntent(get_native_recipe(
                    program["bindings"][stage["id"]]["document"][
                        "base_recipe_id"]).intent))
        scope=(f"step:{stage['method_profile']['document']['name']}:"
               f"{stage['method_profile']['document']['version']}"
               if stage["operation"]=="desulf" or is_r01_step(stage) else "default")
        current=await latest_service_review(
            program["battery_id"],intent=intent,recipe_scope=scope)
        if (current is None or current.identity.chemistry is not chemistry_for_profile(profile)
                or abs(current.identity.nominal_capacity_ah-capacity_ah)>1e-9):
            raise ValueError("independent method registry identity unavailable")
        chosen.append(stage_method_review(current,stage=stage,program=program))
    return tuple(chosen)


async def recheck_original_method_binding(binding,program):
    """Positive current registry recheck of the SAME accepted stage method."""
    if not isinstance(binding,MethodReviewBinding):
        return None
    from battery_registry import latest_service_review
    from pb_domain import ChargeIntent
    stage=next((x for x in program["stages"]
                if x["id"]==binding.stage_id),None)
    if stage is None:
        return None
    try:
        record=await latest_service_review(
            binding.battery_id,intent=ChargeIntent(binding.intent),
            recipe_scope=binding.scope)
        if (record is None or record.review_id!=binding.review_id
                or stage_method_review(record,stage=stage,program=program)!=binding):
            return None
        return record
    except (ValueError,TypeError,KeyError,AttributeError):
        return None


__all__=["MethodReviewBinding","select_original_method_reviews",
         "stage_method_review","recheck_original_method_binding"]
