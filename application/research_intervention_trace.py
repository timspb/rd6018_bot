"""Read the ORIGINAL D18 Step journal-derived historical intervention visits.

The only proof here is an executed version-pinned Step with original native
physical OFF. No claim that a Step changed sulfation, stored charge or CCA.
Never owns hardware, recorder, START, exposure counters or scientific review.
"""
from __future__ import annotations

from collections.abc import Mapping


def original_intervening_steps(
        program,history,first_capacity_session,*,session_id=None):
    if (not isinstance(program,Mapping)
            or not isinstance(history,(tuple,list))
            or not isinstance(first_capacity_session,str)):
        return None
    stages=program.get("stages")
    bindings=program.get("bindings")
    if not isinstance(stages,list) or not isinstance(bindings,Mapping):
        return None
    stage_by_id={s["id"]:s for s in stages
                 if isinstance(s,Mapping) and "id" in s}
    began=False
    evidence=[]
    for event in history:
        if not isinstance(event,Mapping):
            return None
        if not began:
            if event.get("discharge_session")==first_capacity_session:
                began=True
            continue
        stage=stage_by_id.get(event.get("stage"))
        if stage is None:
            return None
        if stage.get("operation")=="desulf":
            # D34.25/D34.26 uses the original budgeted DESULF owner.
            # It is an actual intervention even though it is NOT a generic
            # Step stage. Preserve its true review/budget/OFF provenance
            # in the before/after capacity result.
            from application.research_intervention_desulf_read_model import (
                original_budgeted_desulf_intervention,
            )
            treatment=original_budgeted_desulf_intervention(
                stage,bindings.get(stage["id"]),event,
                battery_id=program.get("battery_id"),
                session_id=session_id)
            if treatment is None:
                return None
            evidence.append(treatment)
            continue
        if stage.get("operation")!="step":
            continue
        ref=event.get("verified_off_reference")
        binding=bindings.get(stage["id"])
        if (event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                or type(event.get("visit")) is not int
                or event["visit"]<1
                or not isinstance(ref,str)
                or not ref.startswith("execution-port-off:")
                or not isinstance(binding,Mapping)
                or binding.get("kind")!="step"
                or binding.get("id")!=stage["recipe"]["name"]
                or binding.get("version")!=stage["recipe"]["version"]
                or not isinstance(binding.get("digest"),str)):
            return None
        observed=event.get("observed")
        exposure=observed.get("charge_exposure") if isinstance(observed,Mapping) else None
        evidence.append({
            "stage_id":stage["id"],
            "visit":event["visit"],
            "original_pinned_recipe_id":binding["id"],
            "original_pinned_recipe_version":binding["version"],
            "original_recipe_digest":binding["digest"],
            "original_physical_off_reference":ref,
            "original_observed_charge_exposure":(
                dict(exposure) if isinstance(exposure,Mapping) else None),
            "chemical_effect_established":False,
            "causal_capacity_recovery_proven":False,
        })
    return evidence if began else None


__all__=["original_intervening_steps"]
