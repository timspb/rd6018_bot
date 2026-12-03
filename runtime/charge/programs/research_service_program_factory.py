"""D34.33: source-backed S01 service composition, not a charge algorithm.

The original Native NORMAL and optional manufacturer's D08 FINISH own all
electrical decisions. The only program limits are the original Native
fallback clock and the independently reviewed manufacturer's FINISH budget.
No generic C20/MIX/DESULF/LOAD_TEST/voltage threshold is synthesized.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256

from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement, ManufacturerFinishReview,
)
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.charge.strategy.main_variables import MAIN_FALLBACK_HOURS
from application.recipe_policy import chemistry_for_profile


_PASSIVE_WALL_S = 60.0  # D18 diagnostics/disposition clock, not a U/I/T value.


def service_program_id(battery_id: str) -> str:
    if type(battery_id) is not str or not battery_id.strip():
        raise ValueError("registered battery identity required")
    return "S01_model_normal_" + sha256(battery_id.encode("utf-8")).hexdigest()[:20]


def native_draft_name(battery_id: str) -> str:
    if type(battery_id) is not str or not battery_id.strip():
        raise ValueError("registered battery identity required")
    return "s01_normal_" + sha256(battery_id.encode("utf-8")).hexdigest()[:20]


def source_backed_s01(*, identity, model: ManufacturerFinishReview,
                      draft, draft_name: str, draft_version: int,
                      version: int) -> dict:
    """One exact-battery service program; never auto-admits a charger.

    A MAIN_ONLY vs separate FINISH decision is not deduced from chemistry:
    it must be an accepted matching manufacturer review. The original
    manufacturer MAIN endpoint remains owned by Native and START preflight.
    """
    if (not isinstance(model, ManufacturerFinishReview)
            or not model.for_battery(identity)
            or getattr(identity, "nominal_capacity_ah", 0) <= 0
            or type(version) is not int or version < 1
            or type(draft_version) is not int or draft_version < 1
            or type(draft_name) is not str or not draft_name):
        raise ValueError("original model/battery service evidence incomplete")
    original=get_native_recipe(draft.base_recipe_id)
    if (original.intent!="normal"
            or chemistry_for_profile(original.profile) is not identity.chemistry):
        raise ValueError("original Native NORMAL chemistry/model mismatch")
    if (model.requirement is FinishRequirement.SEPARATE_FINISH_REQUIRED
            and model.program is None):
        raise ValueError("manufacturer FINISH requires exact executable program")
    if (model.requirement is FinishRequirement.MAIN_ONLY
            and model.program is not None):
        raise ValueError("MAIN_ONLY cannot silently include FINISH")
    source_fallback=next((
        value for key,value in draft.overrides
        if key==MAIN_FALLBACK_HOURS.key
    ),MAIN_FALLBACK_HOURS.default)
    native_max_s=float(source_fallback)*3600.0
    if native_max_s <= 0:
        raise ValueError("original Native fallback budget invalid")
    maker=model.program
    finish_s=float(maker.max_wall_s) if maker is not None else 0.
    # This published upper bound is for D18 stage visits ONLY: the actual
    # Native/FINISH owners keep their independent physical safety limits.
    stages=[
        {"id":"diagnose","operation":"diagnostics",
         "limits":{"max_s":_PASSIVE_WALL_S}},
        {"id":"native_main","operation":"native",
         "recipe":{"name":draft_name,"version":draft_version},
         "limits":{"max_s":native_max_s}},
    ]
    if maker is not None:
        stages.append({
            "id":"manufacturer_finish","operation":"finish",
            "method_reference":model.evidence_reference,
            "method_profile":{"kind":"finish","document":asdict(maker)},
            "limits":{"max_s":finish_s},
        })
    stages.append({
        "id":"disposition","operation":"disposition",
        "limits":{"max_s":_PASSIVE_WALL_S},
    })
    return {
        "id":service_program_id(identity.battery_id),
        "version":version,"battery_id":identity.battery_id,
        "purpose":"routine",
        "limits":{
            "max_total_s":native_max_s+finish_s+2*_PASSIVE_WALL_S,
            "max_transitions":len(stages)+2,
        },
        "stages":stages,
    }


__all__=[
    "service_program_id","native_draft_name","source_backed_s01",
]
