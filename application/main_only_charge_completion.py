"""Exact-model MAIN_ONLY completion -> existing D18 full-charge preparation.

One read-only functional producer. A NORMAL MAIN tail and Native R18 OFF
alone are NOT a full battery-charge conclusion. The independent method/electrolyte
reviewer must confirm model endpoint using the actual matching session records.
This module constructs only the existing ReviewedFullChargePreparation.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite

from application.service_charge_preparation_status import assess_charge_preparation
from runtime.charge.evidence.main_endpoint_assessment import (
    MainEndpointAssessment, MainEndpointStatus,
)
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation


async def qualify_main_only_full_charge(
    *, battery, terminal_session: Mapping,
    current_review, endpoint: MainEndpointAssessment,
    endpoint_trace_session_id: str, endpoint_observed_at_s: float,
    independent_model_review: Callable,
) -> ReviewedFullChargePreparation | None:
    """Complete an independently verified MAIN_ONLY method, without ON/SET.

    independent_model_review is owned by physical/analytical metrology. It
    receives the exact battery, method, session and accepted MAIN endpoint
    timestamp and returns an independent traceable source reference only
    after independently verifying manufacturer endpoint/independent evidence.
    """
    readiness=assess_charge_preparation(
        battery,terminal_session,current_review)
    if (readiness.status!="MODEL_MAIN_ONLY_REQUIRES_INDEPENDENT_ACCEPTANCE"
            or not readiness.terminal_off_historically_witnessed
            or not isinstance(endpoint,MainEndpointAssessment)
            or endpoint.status is not MainEndpointStatus.PROFILE_COMPLETE
            or endpoint.electrical_profile_complete is not True
            or endpoint.free_cv_confirmed is not True
            or endpoint_trace_session_id!=terminal_session.get("v2_trace_session_id")
            or type(endpoint_observed_at_s) not in (int,float)
            or not isfinite(endpoint_observed_at_s)
            or not terminal_session["v2_trace_started_at"]
                <= endpoint_observed_at_s <= terminal_session["saved_at"]
            or not callable(independent_model_review)):
        return None

    finish=current_review.evidence.manufacturer_finish_review
    receipt=terminal_session["normal_terminal_off_observed_v1"]
    physical_off=receipt["off_witness"]
    response=independent_model_review(
        battery,finish,terminal_session["v2_trace_session_id"],
        endpoint_observed_at_s,receipt["observed_at_s"])
    if hasattr(response,"__await__"):
        response=await response
    if (not isinstance(response,str) or not response.strip()
            or response!=response.strip()
            or response in (physical_off,finish.evidence_reference,
                            terminal_session["v2_trace_session_id"])):
        return None
    reviewed=ReviewedFullChargePreparation(
        battery_id=battery.battery_id,
        model_profile_reference=finish.evidence_reference,
        charge_session_reference=terminal_session["v2_trace_session_id"],
        physical_off_reference=physical_off,
        independent_review_reference=response,
        completed_at_s=receipt["observed_at_s"],
        model_profile_applicability_reviewed=True,
        model_charge_endpoint_reviewed=True,
        physical_off_independently_reviewed=True,
    )
    return reviewed if reviewed.valid_for(battery.battery_id) else None


__all__=["qualify_main_only_full_charge"]
