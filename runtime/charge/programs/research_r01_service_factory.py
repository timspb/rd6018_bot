"""Source-qualified R01 composition using original S01 Native and Step owners.

No new electrical limits or clinical conclusion: the immutable reviewed Step
supplies its finite current tail and the original budget supplies all bounds.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256

from runtime.charge.programs.research_program_schema import validate_research_program


def r01_program_id(battery_id: str, scope: str) -> str:
    digest=sha256((battery_id+"\x00"+scope).encode()).hexdigest()[:20]
    return "R01_reviewed_cv_"+digest


def source_backed_r01(*, review, recipe, model_program: dict,
                      version: int) -> dict:
    if (model_program["battery_id"]!=review.identity.battery_id
            or model_program["purpose"]!="routine"
            or type(version) is not int or version<1):
        raise ValueError("R01 requires exact-battery current model NORMAL")
    budget=review.evidence.reviewed_budget
    if budget is None or budget.mixed is not None or (
            budget.recipe_digest!=recipe.digest):
        raise ValueError("R01 requires reviewed original Step budget")
    # A finite current-tail endpoint is part of the reviewed Step itself,
    # NEVER a generic numerical setting supplied by this publisher.
    active=[s for s in recipe.steps if s["action"]=="set"]
    if (len(active)!=1 or not recipe.steps
            or recipe.steps[-1]["action"]!="off"
            or "current_lte" not in active[0]["until"]
            or "timeout_seconds" not in active[0]):
        raise ValueError("R01 requires finite single CV current tail and OFF")
    threshold=active[0]["until"]["current_lte"]
    wall=float(budget.program.max_wall_s)
    if wall<=0 or active[0]["timeout_seconds"]>wall:
        raise ValueError("R01 original owner budget cannot cover current tail")
    stages=deepcopy(model_program["stages"][:-1])
    if (not stages or stages[0]["operation"]!="diagnostics"
            or not any(s["id"]=="native_main"
                       and s["operation"]=="native" for s in stages)):
        raise ValueError("source S01 lacks original Native NORMAL")
    # S01's final NORMAL/FINISH stage originally leads to disposition.
    # Route it to the independent R01 need decision in the new composition.
    stages[-1]["transitions"]=[{"to":"before_r01_review"}]
    normal=next(s for s in stages if s["id"]=="native_main")
    second=deepcopy(normal)
    second["id"]="post_r01_main"
    maker=next((s for s in stages
                if s["operation"]=="finish"),None)
    if maker is not None:
        final_finish=deepcopy(maker)
        final_finish["id"]="post_r01_finish"
        second["transitions"]=[{"to":"post_r01_finish"}]
        final_finish["transitions"]=[{"to":"post_r01_final_rest"}]
        tail=[second,final_finish]
    else:
        second["transitions"]=[{"to":"post_r01_final_rest"}]
        tail=[second]
    stages.extend([
        {"id":"before_r01_review","operation":"analysis",
         "working_s":1., "limits":{"max_s":60.},
         "method_profile":{"kind":"function","document":{
             "charge_stage_id":"native_main",
             "review_scope":"function:after_model_normal"}},
         "transitions":[
             {"to":"reviewed_r01","when":{
                 "stage":"before_r01_review","status":"NO_EFFECT"}},
             {"to":"disposition"}]},
        {"id":"reviewed_r01","operation":"step",
         "recovery_method":"R01",
         "recipe":{"name":recipe.recipe_id,"version":recipe.version},
         "method_reference":review.evidence.method_reference,
         "method_profile":{"kind":"step","document":{
             "name":recipe.recipe_id,"version":recipe.version}},
         "completion":{"goal":{"all":[
             {"field":"is_cv","op":"gte","value":1.,
              "source":"native_rd","max_gap_s":10.},
             {"field":"current_a","op":"lte","value":threshold,
              "source":"native_rd","max_gap_s":10.}]}},
         "limits":{"max_s":wall,
                   "voltage_v":budget.program.domain.max_voltage_v,
                   "current_a":budget.program.domain.max_current_a,
                   "max_sample_gap_s":10.}},
        {"id":"post_r01_rest","operation":"rest",
         "working_s":2.,"limits":{"max_s":60.}},
        {"id":"post_r01_function","operation":"analysis",
         "working_s":1.,"limits":{"max_s":60.},
         "method_profile":{"kind":"function","document":{
             "treatment_stage_id":"reviewed_r01",
             "review_scope":"function:after_r01"}},
         "transitions":[
             {"to":"post_r01_main","when":{
                 "stage":"post_r01_function","status":"NO_EFFECT"}},
             {"to":"disposition"}]},
    ])
    stages.extend(tail)
    stages.extend([
        {"id":"post_r01_final_rest","operation":"rest",
         "working_s":2.,"limits":{"max_s":60.}},
        {"id":"disposition","operation":"disposition",
         "limits":{"max_s":60.}},
    ])
    doc={
        "id":r01_program_id(review.identity.battery_id,review.recipe_scope),
        "version":version,"battery_id":review.identity.battery_id,
        "purpose":"recovery",
        "limits":{"max_total_s":2*model_program["limits"]["max_total_s"]+
                  wall+360.,
                  "max_transitions":len(stages)+6},
        "stages":stages,
    }
    return validate_research_program(doc)


__all__=["r01_program_id","source_backed_r01"]
