"""D063 passive observation into existing D18 positive REST evidence.

The charge owner never certifies REST merely from its own R18 OFF receipt.
The independent metrology/isolation owner supplies a verified interval via
an external callback. No new REST runner, clock, journal or stage owner.
"""
from __future__ import annotations

from collections.abc import Callable
from math import isfinite

from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
from runtime.charge.observability.voltage_relaxation import MAX_CONTINUOUS_GAP_S


async def qualify_recorded_postcharge_rest(
    db, *, charge: ReviewedFullChargePreparation,
    model_rest_method_reference: str,
    minimum_rest_s: float,
    maximum_battery_temp_span_c: float,
    maximum_reported_rest_current_a: float,
    isolation_review: Callable,
) -> ReviewedPostChargeRest | None:
    """Return original positive D18 review, or no completion evidence.

    Isolation review is supplied by the independent physical evidence owner:
    it must establish battery identity, actual RD/BW OFF and no backfeed or
    external battery load for the whole interval. A reference is required.
    """
    if (not isinstance(charge, ReviewedFullChargePreparation)
            or not charge.valid_for(charge.battery_id)):
        return None
    references=(model_rest_method_reference,charge.charge_session_reference,
                charge.independent_review_reference,charge.physical_off_reference)
    if (any(not isinstance(ref,str) or not ref.strip() or ref!=ref.strip()
            for ref in references)
            or len(set(references)) != 4
            or any(type(x) not in (int,float) or not isfinite(x) or x<=0
                   for x in (minimum_rest_s,maximum_battery_temp_span_c))
            or type(maximum_reported_rest_current_a) not in (int,float)
            or not isfinite(maximum_reported_rest_current_a)
            or not 0<=maximum_reported_rest_current_a<=.03
            or not callable(isolation_review)):
        return None

    # Only the single original NORMAL DONE interval (not SAFE_WAIT fragments).
    cursor=await db.execute(
        "SELECT run_key,segment,safe_wait_epoch_s,started_at_s,last_at_s "
        "FROM voltage_relaxation_runs "
        "WHERE battery_id=? AND session_id=? AND continuation='DONE' "
        "AND safe_wait_epoch_s>=? "
        "ORDER BY last_at_s DESC LIMIT 2",
        (charge.battery_id,charge.charge_session_reference,charge.completed_at_s),
    )
    candidates=await cursor.fetchall()
    if len(candidates)!=1:
        return None
    key,segment,epoch,start,last=candidates[0]
    values=(epoch,start,last)
    if (not isinstance(key,str) or not key or type(segment) is not int
            or any(type(x) not in (int,float) or not isfinite(x) for x in values)
            or epoch<charge.completed_at_s
            or start<epoch or last-start<minimum_rest_s):
        return None
    cursor=await db.execute(
        "SELECT timestamp_s,elapsed_s,battery_voltage_v,battery_current_a,"
        "battery_temp_c,source_age_s FROM voltage_relaxation_samples "
        "WHERE run_key=? AND segment=? ORDER BY timestamp_s",
        (key,segment),
    )
    samples=await cursor.fetchall()
    if len(samples)<3:
        return None
    previous=None
    temperatures=[]
    for stamp,elapsed,voltage,current,temp,age in samples:
        values=(stamp,elapsed,voltage,current,temp,age)
        if (any(type(x) not in (int,float) or not isfinite(x) for x in values)
                or voltage<=0 or abs(current)>maximum_reported_rest_current_a or age<0
                or abs((stamp-start)-elapsed)>1e-3
                or stamp<start or stamp>last):
            return None
        if previous is not None and not 0<stamp-previous<=MAX_CONTINUOUS_GAP_S:
            return None
        previous=stamp
        temperatures.append(temp)
    if (abs(samples[0][0]-start)>1e-3 or abs(samples[-1][0]-last)>1e-3
            or max(temperatures)-min(temperatures)>maximum_battery_temp_span_c):
        return None

    external=isolation_review(
        charge.battery_id,charge.charge_session_reference,epoch,last)
    if hasattr(external,"__await__"):
        external=await external
    if (not isinstance(external,str) or not external.strip()
            or external!=external.strip()
            or external in references):
        return None
    review=ReviewedPostChargeRest(
        battery_id=charge.battery_id,
        charge_session_reference=charge.charge_session_reference,
        rest_observation_reference=f"d063:{key}:{segment}:{int(start)}",
        independent_review_reference=external,
        started_at_s=start,
        completed_at_s=last,
        model_rest_method_reference=model_rest_method_reference,
        rest_method_qualified=True,
        comparable_starting_conditions_reviewed=True,
        physical_output_off_throughout_reviewed=True,
    )
    return review if review.valid_for(charge) else None


__all__=["qualify_recorded_postcharge_rest"]
