"""D34 typed *composition*, not a second charger/executor/DSL.

Stages reference immutable existing step/native recipes and D18 reviewed
discharge programs. A stage is never an actuator command. Routing consumes
independent stage results and locally qualified observations only.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
import re
from typing import Any, Mapping

from runtime.charge.analytics.research_conditions import validate_condition

_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
_PURPOSES = frozenset({"routine","diagnostic","recovery","research"})
_OPERATIONS = frozenset({
    "diagnostics","step","native","main","finish","mix","desulf",
    "rest","manual","analysis","bw_discharge","capacity","disposition",
})
_OWNER_OPERATIONS = frozenset({"step","native","main","finish","mix","desulf",
                                "bw_discharge","capacity"})
_RECIPE_OPERATIONS = frozenset({"step","native"})
_LIMITS = frozenset({"max_s","max_sample_gap_s","voltage_v","current_a",
                     "temperature_c","charge_ah","charge_wh",
                     "discharge_ah","discharge_wh"})


def _positive_number(value,label):
    if type(value) not in (int,float) or not isfinite(value) or value<=0:
        raise ValueError(f"{label}: positive finite limit required")
    return float(value)


def validate_research_program(document: Mapping[str,Any]) -> dict:
    """Return canonical bounded composition; no hardware admission or IO."""
    if type(document) is not dict or set(document)!={
        "id","version","battery_id","purpose","limits","stages"}:
        raise ValueError("expected id/version/battery_id/purpose/limits/stages")
    name,version,battery,purpose=(document[k] for k in (
        "id","version","battery_id","purpose"))
    if (_ID.fullmatch(name) is None if type(name) is str else True):
        raise ValueError("invalid research program id")
    if type(version) is not int or version<1:
        raise ValueError("invalid program version")
    if type(battery) is not str or not battery.strip() or len(battery)>128:
        raise ValueError("battery identity required")
    if purpose not in _PURPOSES:
        raise ValueError("invalid purpose")
    budget=document["limits"]
    if (type(budget) is not dict or set(budget)!={"max_total_s","max_transitions"}
            or type(budget["max_transitions"]) is not int
            or not 1<=budget["max_transitions"]<=1000):
        raise ValueError("bounded total transitions required")
    _positive_number(budget["max_total_s"],"max_total_s")
    stages=document["stages"]
    if type(stages) is not list or not 1<=len(stages)<=64:
        raise ValueError("bounded nonempty stages required")
    ids=set()
    compiled=[]
    for index,step in enumerate(stages):
        if (type(step) is not dict or not {"id","operation","limits"}.issubset(step)
                or not set(step).issubset({
                    "id","operation","limits","recipe","method_reference",
                    "max_visits","transitions","observation_field",
                    "completion","on_repeat_exhausted","method_profile","working_s",
                    "recovery_method",
                })):
            raise ValueError(f"stage {index}: unsupported structure")
        identity=step["id"]
        if (type(identity) is not str or _ID.fullmatch(identity) is None
                or identity in ids):
            raise ValueError(f"stage {index}: duplicate/invalid id")
        ids.add(identity)
        operation=step["operation"]
        if operation not in _OPERATIONS:
            raise ValueError(f"stage {identity}: unsupported operation")
        limits=step["limits"]
        if (type(limits) is not dict or "max_s" not in limits
                or not set(limits).issubset(_LIMITS)):
            raise ValueError(f"stage {identity}: max_s and supported bounds required")
        clean_limits={k:_positive_number(v,k) for k,v in limits.items()}
        if (set(limits)-{"max_s","max_sample_gap_s"}
                and "max_sample_gap_s" not in limits):
            raise ValueError(f"stage {identity}: measurement limit needs freshness")
        if "working_s" in step:
            if _positive_number(step["working_s"],"working_s")>clean_limits["max_s"]:
                raise ValueError(f"stage {identity}: working time exceeds max_s")
            if operation not in ("rest","diagnostics","analysis","disposition"):
                raise ValueError("working_s is only applicable to passive stages")
        max_visits=step.get("max_visits",1)
        if type(max_visits) is not int or not 1<=max_visits<=20:
            raise ValueError(f"stage {identity}: invalid maximum visits")
        if operation in _RECIPE_OPERATIONS:
            recipe=step.get("recipe")
            if (type(recipe) is not dict or set(recipe)!={"name","version"}
                    or type(recipe["name"]) is not str
                    or _ID.fullmatch(recipe["name"]) is None
                    or type(recipe["version"]) is not int
                    or recipe["version"]<1):
                raise ValueError(f"stage {identity}: exact immutable recipe revision required")
        elif "recipe" in step:
            raise ValueError(f"stage {identity}: this module uses existing method owner, not a generic SET")
        r01=(operation=="step" and step.get("recovery_method")=="R01")
        if "recovery_method" in step and not r01:
            raise ValueError("only independently reviewed R01 Step recovery is supported")
        if r01 and (purpose not in ("research","recovery")
                    or max_visits!=1 or not isinstance(step.get("completion"),dict)
                    or "goal" not in step["completion"]):
            raise ValueError("R01 requires finite single-visit CV goal and reviewed recovery purpose")
        if operation in ("main","finish","mix","desulf","bw_discharge","capacity") or r01:
            if (type(step.get("method_reference")) is not str
                    or not step["method_reference"].strip()):
                raise ValueError(f"stage {identity}: reviewed method reference required")
        elif "method_reference" in step:
            if (operation!="rest" or not isinstance(step.get("method_profile"),dict)
                    or step["method_profile"].get("kind")!="rest"
                    or not isinstance(step["method_reference"],str)
                    or not step["method_reference"].strip()):
                raise ValueError("unnecessary method_reference")
        if "method_profile" in step:
            method=step["method_profile"]
            if (operation not in ("main","mix","desulf","finish",
                                 "bw_discharge","capacity","rest","analysis")
                    and not r01
                    or type(method) is not dict
                    or set(method)!={"kind","document"}
                    or method["kind"] not in (
                        "native","step","finish","d18","rest","function")
                    or (operation=="analysis") != (method["kind"]=="function")
                    or type(method["document"]) is not dict):
                raise ValueError(f"stage {identity}: invalid typed method_profile")
        if r01 and (step.get("method_profile") != {
                "kind":"step","document":dict(step["recipe"])}):
            raise ValueError("R01 must pin its exact reviewed Step recipe")
        if operation=="manual":
            if (type(step.get("observation_field")) is not str
                    or not step["observation_field"].startswith("sg_cell_")):
                raise ValueError("manual stage requires bank SG measurement field")
        elif "observation_field" in step:
            raise ValueError("manual field only for manual observations")
        if "completion" in step:
            completion=step["completion"]
            if (type(completion) is not dict or not completion
                    or not set(completion).issubset({"goal","dose","no_effect_after_s"})):
                raise ValueError(f"stage {identity}: unsupported active completion")
            if "goal" in completion:
                validate_condition(completion["goal"])
            if "dose" in completion:
                dose=completion["dose"]
                if (type(dose) is not dict or set(dose)!={"field","gte"}
                        or dose["field"] not in (
                            "charge_ah","charge_wh","discharge_ah","discharge_wh")):
                    raise ValueError(f"stage {identity}: invalid actual dose")
                _positive_number(dose["gte"],"planned dose")
            if "no_effect_after_s" in completion:
                if "goal" not in completion:
                    raise ValueError("no-effect requires actual goal predicate")
                if _positive_number(completion["no_effect_after_s"],
                                    "no effect deadline")>clean_limits["max_s"]:
                    raise ValueError("no-effect deadline exceeds stage max_s")
            if not ({"goal","dose"} & set(completion)):
                raise ValueError("completion requires a goal or planned dose")
        if "on_repeat_exhausted" in step and (
                type(step["on_repeat_exhausted"]) is not str
                or not step["on_repeat_exhausted"]):
            raise ValueError("repeat exhaustion needs a named assessment stage")
        transitions=step.get("transitions")
        if transitions is None:
            transitions=([{"to":stages[index+1]["id"]}] if index+1<len(stages) else [])
        if type(transitions) is not list or len(transitions)>12:
            raise ValueError(f"stage {identity}: bounded route choices required")
        otherwise=0
        for edge in transitions:
            if type(edge) is not dict or set(edge) not in (
                    {"to"},{"to","when"}):
                raise ValueError(f"stage {identity}: invalid route")
            if type(edge["to"]) is not str:
                raise ValueError("invalid route target")
            if "when" in edge:
                validate_condition(edge["when"])
            else:
                otherwise+=1
        if otherwise>1 or (transitions and otherwise!=1):
            raise ValueError(f"stage {identity}: explicit fallback route required")
        compiled.append({**step,"limits":clean_limits,
                         "max_visits":max_visits,"transitions":transitions})
    for stage in compiled:
        if "on_repeat_exhausted" in stage and (
                stage["on_repeat_exhausted"] not in ids
                or stage["on_repeat_exhausted"]==compiled[0]["id"]
                or stage["on_repeat_exhausted"]==stage["id"]):
            raise ValueError("repeat exhaustion target is invalid")
        for edge in stage["transitions"]:
            if edge["to"] not in ids:
                raise ValueError(f"stage {stage['id']}: missing route target")
            if edge["to"]==compiled[0]["id"]:
                raise ValueError("initial diagnosis cannot be implicitly re-entered")
    # A post-model functional gate is read-only and can consume only a
    # preceding completed original Native charge within the same programme.
    # This never creates a new diagnostic method or changes charge bounds.
    for index,step in enumerate(compiled):
        profile=step.get("method_profile")
        if not isinstance(profile,dict) or profile.get("kind")!="function":
            continue
        config=profile["document"]
        if "treatment_stage_id" in config:
            if (step["operation"]!="analysis"
                    or set(config)!={"treatment_stage_id","review_scope"}
                    or not isinstance(config["treatment_stage_id"],str)
                    or not isinstance(config["review_scope"],str)
                    or not config["review_scope"].strip()
                    or index<2):
                raise ValueError("post-treatment function requires exact independent review")
            # Deliberately narrow D18 composition: ORIGINAL physical
            # R01/R02/MIX treatment -> actual REST -> function review. No
            # bypass via a previous or unrelated method's result.
            treatment=compiled[index-2]
            resting=compiled[index-1]
            from_stage=config["treatment_stage_id"]
            if (treatment["id"]!=from_stage
                    or not (treatment["operation"] in ("desulf","mix")
                            or treatment["operation"]=="step"
                               and treatment.get("recovery_method")=="R01")
                    or resting["operation"]!="rest"
                    or not any(edge["to"]==resting["id"]
                               for edge in treatment["transitions"])
                    or not any(edge["to"]==step["id"]
                               for edge in resting["transitions"])):
                raise ValueError("post-treatment D11 gate requires original treatment and REST")
            continue
        if (step["operation"]!="analysis"
                or not {"charge_stage_id","review_scope"}.issubset(config)
                or not set(config).issubset(
                    {"charge_stage_id","review_scope","load_test"})
                or not isinstance(config["charge_stage_id"],str)
                or not isinstance(config["review_scope"],str)
                or not config["review_scope"].strip()
                or config["charge_stage_id"] not in ids
                or not any(prior["id"]==config["charge_stage_id"]
                           and prior["operation"]=="native"
                           for prior in compiled[:index])):
            raise ValueError("post-model function gate needs preceding original Native")
        if "load_test" in config:
            method=config["load_test"]
            source_id=method.get("stage_id") if isinstance(method,dict) else None
            native_at=next(i for i,s in enumerate(compiled)
                           if s["id"]==config["charge_stage_id"])
            source_at=next((i for i,s in enumerate(compiled[:index])
                            if s["id"]==source_id),None)
            source=(compiled[source_at] if source_at is not None else None)
            if (not isinstance(method,dict)
                    or set(method)!={"stage_id","criterion_reference",
                                     "minimum_terminal_voltage_v",
                                     "voltage_uncertainty_v"}
                    or source is None or source_at<=native_at
                    or source["operation"]!="bw_discharge"
                    or source.get("method_profile",{}).get("kind")!="d18"
                    or source["method_profile"]["document"].get("mode")!="LOAD_TEST"
                    or not any(s["operation"]=="rest"
                               for s in compiled[native_at+1:source_at])):
                raise ValueError(
                    "function gate needs model NORMAL, REST and reviewed D18 LOAD_TEST")
    # R01 is not a generic post-NORMAL tail recipe. An explicit current
    # independent functional INSufficiency decision must select it; an
    # unconditional/default edge or a stale initial diagnosis cannot.
    for step in compiled:
        if (step.get("operation")!="step"
                or step.get("recovery_method")!="R01"):
            continue
        incoming=[(before,edge) for before in compiled
                  for edge in before["transitions"]
                  if edge["to"]==step["id"]]
        if (not incoming or any(
                before["operation"]!="analysis"
                or before.get("method_profile",{}).get("kind")!="function"
                or edge.get("when")!={
                    "stage":before["id"],"status":"NO_EFFECT"}
                for before,edge in incoming)):
            raise ValueError(
                "R01 requires independent post-NORMAL insufficiency route")
    # Require program-ordered, explicit charge/rest preparation for any
    # advertised CAPACITY step. The D18 owner still verifies physical proof.
    for index,stage in enumerate(compiled):
        if stage["operation"]=="capacity" and (
                index<2 or compiled[index-1]["operation"]!="rest"
                or compiled[index-2]["operation"] not in (
                    "main","native","finish","step")):
            raise ValueError("CAPACITY requires explicit model charge and REST")
    # Conservative route-level restriction: no direct bypass into a
    # CAPACITY stage without the preceding REST evidence path.
    for index,stage in enumerate(compiled):
        if stage["operation"]=="capacity":
            predecessors={s["id"] for s in compiled for edge in s["transitions"]
                          if edge["to"]==stage["id"]}
            if predecessors!={compiled[index-1]["id"]}:
                raise ValueError("CAPACITY transition must follow REST review")
    # All stages must be reachable from the first stage.
    seen={compiled[0]["id"]}
    changed=True
    while changed:
        before=len(seen)
        seen|={edge["to"] for s in compiled if s["id"] in seen
               for edge in s["transitions"]}
        changed=len(seen)!=before
    if seen!=ids:
        raise ValueError("unreachable program stage")
    if compiled[0]["operation"]!="diagnostics":
        raise ValueError("every service program starts with diagnostics")
    if any(s["operation"] in ("capacity","bw_discharge") for s in compiled):
        if not any(s["operation"] in ("main","native","disposition") and
                   not s["transitions"] for s in compiled):
            raise ValueError("discharge needs explicit final charge/disposition")
    return {
        "id":name,"version":version,"battery_id":battery,"purpose":purpose,
        "limits":{"max_total_s":float(budget["max_total_s"]),
                  "max_transitions":budget["max_transitions"]},
        "stages":compiled,
    }


def pin_program_dependencies(document, step_library, native_library):
    """Freeze exact recipe revisions in the immutable composite document."""
    normalized=validate_research_program(document)
    bindings={}
    for stage in normalized["stages"]:
        if stage["operation"]=="step":
            recipe=step_library.load(stage["recipe"]["name"],
                                     stage["recipe"]["version"])
            from runtime.charge.programs.recipe_preflight import inspect_recipe
            if not inspect_recipe(recipe).admissible_structure or recipe.draft_only:
                raise ValueError("selected step recipe cannot execute")
            bindings[stage["id"]]={"kind":"step","id":recipe.recipe_id,
                                   "version":recipe.version,"digest":recipe.digest}
        elif stage["operation"]=="native":
            from runtime.charge.programs.native_recipe_session import require_supported_native_execution
            draft=native_library.load(stage["recipe"]["name"],
                                      stage["recipe"]["version"])
            require_supported_native_execution(draft)
            bindings[stage["id"]]={"kind":"native","name":stage["recipe"]["name"],
                                   "version":stage["recipe"]["version"],
                                   "document":draft.as_document()}
        if "method_profile" in stage:
            from .research_method_bindings import snapshot_method
            bindings[stage["id"]]=snapshot_method(
                stage,native_library,step_library=step_library,
                battery_id=normalized["battery_id"])
    return {**normalized,"bindings":bindings}


__all__=["validate_research_program","pin_program_dependencies",
         "_OPERATIONS"]
