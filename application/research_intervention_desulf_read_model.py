"""Original D18 approved DESULF intervention in before/after C20 history.

Read-only scientific provenance projection. A completed step/ledger, physical
OFF and original pinned review are evidence of performed intervention, NOT of
actual PbSO4 removal or practical capacity gain. No charge/budget authority.
"""
from __future__ import annotations

from collections.abc import Mapping


def original_budgeted_desulf_intervention(
        stage,binding,event,*,battery_id=None,session_id=None):
    if (not isinstance(stage,Mapping)
            or stage.get("operation")!="desulf"
            or stage.get("max_visits")!=1
            or not isinstance(binding,Mapping)
            or binding.get("kind")!="step"
            or not isinstance(event,Mapping)
            or event.get("stage")!=stage.get("id")
            or event.get("visit")!=1
            or event.get("outcome")!="COMPLETED"):
        return None
    method=stage.get("method_profile")
    source=(method.get("document") if isinstance(method,Mapping)
            and method.get("kind")=="step" else None)
    if (not isinstance(source,Mapping)
            or binding.get("id")!=source.get("name")
            or binding.get("version")!=source.get("version")
            or binding.get("method_reference")!=stage.get("method_reference")
            or not isinstance(binding.get("digest"),str)
            or not binding["digest"]):
        return None
    witness=event.get("verified_off_reference")
    observed=event.get("observed")
    actual=(observed.get("model_desulf")
            if isinstance(observed,Mapping) else None)
    if (not isinstance(witness,str)
            or not witness.startswith("execution-port-off:")
            or not isinstance(actual,Mapping)
            or actual.get("stage_id")!=stage["id"]
            or (battery_id is not None
                and actual.get("battery_id")!=battery_id)
            or (session_id is not None
                and actual.get("session_id")!=session_id)
            or not isinstance(actual.get("session_id"),str)
            or not actual["session_id"]
            or not isinstance(actual.get("battery_id"),str)
            or not actual["battery_id"]
            or actual.get("method_reference")!=stage["method_reference"]
            or actual.get("recipe_digest")!=binding["digest"]
            or actual.get("physical_off_witness")!=witness
            or type(actual.get("review_id")) is not int
            or actual["review_id"]<1
            or not isinstance(actual.get("budget_retirement_reference"),str)
            or not actual["budget_retirement_reference"]
            or not isinstance(actual.get("completed_phases"),list)
            or not actual["completed_phases"]
            or actual.get("chemical_effect_qualified") is not False):
        return None
    exposure=observed.get("charge_exposure")
    return {
        "stage_id":stage["id"],"visit":1,
        "method_kind":"original_reviewed_budgeted_DESULF",
        "original_pinned_recipe_id":binding["id"],
        "original_pinned_recipe_version":binding["version"],
        "original_recipe_digest":binding["digest"],
        "original_review_id":actual["review_id"],
        "original_budget_retirement_reference":
            actual["budget_retirement_reference"],
        "original_physical_off_reference":witness,
        "original_observed_charge_exposure":(
            dict(exposure) if isinstance(exposure,Mapping) else None),
        "chemical_effect_established":False,
        "causal_capacity_recovery_proven":False,
    }


__all__=["original_budgeted_desulf_intervention"]
