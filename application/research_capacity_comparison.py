"""Review two actual D18 CAPACITY results without fabricating restoration.

The original D18 monitor owns Ah/Wh and final physical OFF. Independent
metrology must review temperature and starting-condition comparability.
One selected method revision is NOT proof that measurements are comparable.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
import json
from typing import Any,Mapping

from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
from runtime.discharge.program import DischargeProgram,DischargeRegulation
from runtime.discharge.stop_policy import Result


@dataclass(frozen=True)
class IndependentCapacityPairReview:
    battery_id:str
    first_discharge_session_id:str
    second_discharge_session_id:str
    discharge_method_reference:str
    evidence_reference:str
    temperature_comparable:bool
    preparation_comparable:bool
    first_absolute_uncertainty_ah:float|None=None
    second_absolute_uncertainty_ah:float|None=None
    minimum_practical_gain_ah:float|None=None
    minimum_relevant_loss_ah:float|None=None

    def valid_for(self,*,battery_id,first_session,second_session,method):
        return (self.battery_id==battery_id
                and self.first_discharge_session_id==first_session
                and self.second_discharge_session_id==second_session
                and first_session!=second_session
                and self.discharge_method_reference==method
                and isinstance(self.evidence_reference,str)
                and self.evidence_reference.strip()==self.evidence_reference
                and bool(self.evidence_reference)
                and self.evidence_reference not in
                    (first_session,second_session,method,battery_id)
                and type(self.temperature_comparable) is bool
                and type(self.preparation_comparable) is bool
                and all(x is None or (
                    type(x) in (int,float) and isfinite(x) and x>0)
                    for x in (self.first_absolute_uncertainty_ah,
                              self.second_absolute_uncertainty_ah,
                              self.minimum_practical_gain_ah,
                              self.minimum_relevant_loss_ah)))


def _prepared_pair(history,leg):
    observed={s["stage"]:s.get("observed") for s in history
              if isinstance(s,Mapping) and s.get("stage") in
                  (leg.charge_stage_id,leg.rest_stage_id)}
    if (leg.charge_stage_id not in observed
            or leg.rest_stage_id not in observed):
        return None
    charge_data=(observed[leg.charge_stage_id] or {}).get("full_charge_preparation")
    rest_data=(observed[leg.rest_stage_id] or {}).get("postcharge_rest_review")
    if not isinstance(charge_data,dict) or not isinstance(rest_data,dict):
        return None
    try:
        charge=ReviewedFullChargePreparation(**charge_data)
        rest=ReviewedPostChargeRest(**rest_data)
    except (TypeError,ValueError):
        return None
    return (charge,rest) if (charge.valid_for(leg.discharge_profile.battery_id)
                             and rest.valid_for(charge)) else None


async def compare_original_capacity_visits(binding,cursor,terminal):
    """Report only checked comparable Ah; no automatic recovery claim.

    Called *after* original paired terminal verification and before original
    D18 cursor advance. Comparison is a read-only element of that same visit
    event, and never authorizes or blocks the second physical load.
    """
    if len(binding.legs)<2 or terminal is None:
        return None
    current_id=cursor.plan.steps[cursor.position].reference
    current_leg=binding.for_load(current_id)
    if current_leg is None:
        return None
    candidates=[leg for leg in binding.legs
                if leg.load_stage_id!=current_id and
                any(event.get("stage")==leg.load_stage_id
                    for event in cursor.research_stage_history)]
    if not candidates:
        return None
    previous_leg=candidates[-1]
    first_event=next((x for x in reversed(cursor.research_stage_history)
                      if x.get("stage")==previous_leg.load_stage_id),None)
    if first_event is None:
        return None
    before=(first_event.get("observed") or {}).get("discharge")
    after_tick=terminal.tick
    after=after_tick.metadata()
    profile=cursor.plan.steps[cursor.position].program
    if (not isinstance(before,Mapping)
            or before.get("finalized_result")!=Result.FULL.value
            or before.get("off_proven") is not True
            or terminal.finalized_result() is not Result.FULL
            or after_tick.attempt.qualified_coverage is not True
            or previous_leg.discharge_profile!=current_leg.discharge_profile
            or profile!=current_leg.discharge_profile
            or profile.mode is not DischargeProgram.CAPACITY
            or profile.regulation is not DischargeRegulation.CC
            or after_tick.decision.request_off is not True):
        return None
    first=_prepared_pair(cursor.research_stage_history,previous_leg)
    charge,rest=cursor.pending_capacity_charge,cursor.pending_capacity_rest
    if (first is None or not isinstance(charge,ReviewedFullChargePreparation)
            or not isinstance(rest,ReviewedPostChargeRest)
            or not charge.valid_for(profile.battery_id)
            or not rest.valid_for(charge)
            or charge.model_profile_reference!=first[0].model_profile_reference
            or charge.physical_off_reference==first[0].physical_off_reference
            or charge.completed_at_s<=first[0].completed_at_s
            or rest.rest_observation_reference==first[1].rest_observation_reference
            or rest.started_at_s<=first[1].completed_at_s
            or first[1].completed_at_s>=charge.completed_at_s):
        return None
    q1,q2=before.get("observed_ah"),after.get("observed_ah")
    w1,w2=before.get("observed_wh"),after.get("observed_wh")
    first_session,second_session=before.get("session_id"),after.get("session_id")
    if (any(type(x) not in (int,float) or not isfinite(x) or x<=0
            for x in (q1,q2,w1,w2))
            or any(not isinstance(x,str) or not x for x in
                   (first_session,second_session))
            or first_session==second_session):
        return None
    evidence=None
    source=binding.sources.comparison_review
    if callable(source):
        evidence=source(
            profile.battery_id,first_session,second_session,profile,
            first[0],first[1],charge,rest,
            dict(before),dict(after))
        if hasattr(evidence,"__await__"):
            evidence=await evidence
    qualified=(isinstance(evidence,IndependentCapacityPairReview)
               and evidence.valid_for(
                   battery_id=profile.battery_id,first_session=first_session,
                   second_session=second_session,method=profile.method_reference)
               and evidence.temperature_comparable is True
               and evidence.preparation_comparable is True)
    payload={
        "status":("COMPARABLE_REVIEWED" if qualified
                  else "COMPARABILITY_NOT_ESTABLISHED"),
        "battery_id":profile.battery_id,
        "method_reference":profile.method_reference,
        "first_discharge_session":first_session,
        "second_discharge_session":second_session,
        "first_charge_off_reference":first[0].physical_off_reference,
        "second_charge_off_reference":charge.physical_off_reference,
        "first_rest_observation":first[1].rest_observation_reference,
        "second_rest_observation":rest.rest_observation_reference,
        "first_observed_ah":q1,
        "second_observed_ah":q2,
        "first_observed_wh":w1,
        "second_observed_wh":w2,
        "scientific_review_reference":evidence.evidence_reference if qualified else None,
        "automatically_proves_recovery":False,
    }
    from application.research_intervention_trace import original_intervening_steps
    payload["intervening_original_steps"]=original_intervening_steps(
        json.loads(cursor.plan.research_document_json),
        cursor.research_stage_history,first_session,
        session_id=charge.charge_session_reference)
    if qualified:
        payload.update(
            difference_ah=q2-q1,
            relative_change_percent=(q2-q1)*100/q1,
            difference_wh=w2-w1,
        )
        from runtime.discharge.capacity_effect_assessment import assess_capacity_difference
        payload["observed_change_assessment"]=assess_capacity_difference(
            q1,q2,
            first_uncertainty_ah=evidence.first_absolute_uncertainty_ah,
            second_uncertainty_ah=evidence.second_absolute_uncertainty_ah,
            minimum_gain_ah=evidence.minimum_practical_gain_ah,
            minimum_relevant_loss_ah=evidence.minimum_relevant_loss_ah)
        if payload["intervening_original_steps"] is None:
            payload["observed_change_assessment"]={
                "status":"INTERVENTION_HISTORY_NOT_QUALIFIED",
                "causal_recovery_proven":False}
    return payload


__all__=["IndependentCapacityPairReview","compare_original_capacity_visits"]
