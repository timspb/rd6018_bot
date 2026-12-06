"""D34 exact-method snapshots using EXISTING Native, D18 and FINISH schemas.

The immutable composite version owns these parameters. No new algorithm,
registrar, hardware action or method-specific default is introduced here.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Mapping

from runtime.discharge.stop_policy import Limits
from runtime.discharge.program import (
    ReviewedProgram,DischargeProgram,DischargeRegulation,
)
from runtime.charge.strategy.manufacturer_finish_program import (
    finish_program_from_document,
)
from .native_recipe_session import require_supported_native_execution


def deserialize_reviewed_d18(document:dict)->ReviewedProgram:
    required=set(ReviewedProgram.__dataclass_fields__)
    if type(document) is not dict or set(document)!=required:
        raise ValueError("reviewed D18 document requires every named method field")
    bounds=document.get("limits")
    if type(bounds) is not dict or set(bounds)!=set(Limits.__dataclass_fields__):
        raise ValueError("exact D18 physical exposure bounds required")
    payload={**document,
             "limits":Limits(**bounds),
             "mode":DischargeProgram(document["mode"]),
             "regulation":DischargeRegulation(document["regulation"])}
    return ReviewedProgram(**payload)


def snapshot_method(stage:Mapping,native_library,*,battery_id:str,
                    step_library=None)->dict:
    method=stage.get("method_profile")
    if type(method) is not dict or set(method)!={"kind","document"}:
        raise ValueError("reviewed method_profile must be typed and complete")
    kind=method["kind"]
    document=method["document"]
    if kind=="function":
        # An ANALYSIS stage only selects a read-only existing post-NORMAL
        # registry review. It does not own power, review writing or a new
        # chemistry threshold. Exact scope and source Native are published.
        if (stage["operation"]=="analysis"
                and type(document) is dict
                and set(document)=={"treatment_stage_id","review_scope"}
                and all(type(document[k]) is str and document[k].strip()
                        and len(document[k])<=128
                        for k in ("treatment_stage_id","review_scope"))):
            return {"kind":"function","document":dict(document)}
        if (stage["operation"]!="analysis"
                or type(document) is not dict
                or not {"charge_stage_id","review_scope"}.issubset(document)
                or not set(document).issubset(
                    {"charge_stage_id","review_scope","load_test"})
                or any(type(document[k]) is not str
                       or not document[k].strip()
                       or len(document[k])>128
                       for k in ("charge_stage_id","review_scope"))):
            raise ValueError("function analysis needs exact Native and review scope")
        if "load_test" in document:
            method=document["load_test"]
            from math import isfinite
            if (type(method) is not dict
                    or set(method)!={"stage_id","criterion_reference",
                                     "minimum_terminal_voltage_v",
                                     "voltage_uncertainty_v"}
                    or any(type(method[k]) is not str
                           or not method[k].strip() or len(method[k])>128
                           for k in ("stage_id","criterion_reference"))
                    or any(type(method[k]) not in (int,float)
                           or not isfinite(method[k]) for k in (
                        "minimum_terminal_voltage_v","voltage_uncertainty_v"))
                    or method["minimum_terminal_voltage_v"]<=0
                    or method["voltage_uncertainty_v"]<=0):
                raise ValueError("reviewed load function criterion incomplete")
        return {"kind":"function","document":dict(document)}
    if kind=="step":
        # DESULF and independently reviewed R01 CV both use the same
        # ORIGINAL audited Step/budget owner, never a new command runner.
        r01=(stage["operation"]=="step"
             and stage.get("recovery_method")=="R01")
        if ((stage["operation"]!="desulf" and not r01)
                or step_library is None
                or type(document) is not dict
                or set(document)!={"name","version"}
                or type(document["name"]) is not str
                or type(document["version"]) is not int):
            raise ValueError("reviewed recovery needs exact source Step recipe")
        recipe=step_library.load(document["name"],document["version"])
        from .recipe_preflight import inspect_recipe
        if not inspect_recipe(recipe).admissible_structure or recipe.draft_only:
            raise ValueError("reviewed recovery Step cannot execute")
        return {"kind":"step","id":recipe.recipe_id,
                "version":recipe.version,"digest":recipe.digest,
                "method_reference":stage["method_reference"]}
    if kind=="native":
        if (type(document) is not dict or set(document)!={"name","version"}
                or type(document["name"]) is not str
                or type(document["version"]) is not int):
            raise ValueError("exact native method name/revision required")
        draft=native_library.load(document["name"],document["version"])
        require_supported_native_execution(draft)
        if stage["operation"] not in ("main","mix","desulf"):
            raise ValueError("native method cannot stand in for FINISH/BW")
        from .native_recipe_catalog import get_native_recipe
        base=get_native_recipe(draft.base_recipe_id)
        return {"kind":"native","name":document["name"],
                "version":document["version"],
                "source_recipe":base.recipe_id,
                "reviewed_document":draft.as_document()}
    if kind=="finish":
        if stage["operation"]!="finish":
            raise ValueError("typed FINISH only for FINISH stage")
        reviewed=finish_program_from_document(document)
        if reviewed.source_reference!=stage["method_reference"]:
            raise ValueError("FINISH source reference differs from method")
        return {"kind":"finish","document":asdict(reviewed)}
    if kind=="rest":
        from runtime.discharge.postcharge_rest import PostChargeRestMethod
        if stage["operation"]!="rest":
            raise ValueError("typed REST only for REST stage")
        reviewed=PostChargeRestMethod(**document)
        if (reviewed.method_reference!=stage.get("method_reference")
                or reviewed.minimum_rest_s>=stage["limits"]["max_s"]):
            raise ValueError("REST method reference or stage duration mismatch")
        return {"kind":"rest","document":asdict(reviewed)}
    if kind=="d18":
        if stage["operation"] not in ("bw_discharge","capacity"):
            raise ValueError("D18 load only for discharge stage")
        profile=deserialize_reviewed_d18(document)
        if (profile.battery_id!=battery_id
                or profile.method_reference!=stage["method_reference"]):
            raise ValueError("D18 battery/method identity mismatch")
        if stage["operation"]=="capacity" and profile.mode is not DischargeProgram.CAPACITY:
            raise ValueError("CAPACITY requires reviewed full CC discharge method")
        if stage["operation"]=="bw_discharge" and profile.mode is DischargeProgram.CAPACITY:
            raise ValueError("capacity cannot bypass charge/rest preparation")
        return {"kind":"d18","document":{
            **asdict(profile),
            "mode":profile.mode.value,
            "regulation":profile.regulation.value,
        }}
    raise ValueError("unsupported physical method profile")


__all__=["snapshot_method","deserialize_reviewed_d18"]
