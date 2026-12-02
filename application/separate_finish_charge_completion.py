"""Exact-model physically completed FINISH -> original D18 full charge evidence.

Only existing MAIN session, FINISH original durable recipe owner, model review
and independently inspected post-FINISH OFF can establish a candidate. The
independent model reviewer must also validate the full charge method (U/I/T,
electrolyte and history when required). No second charge controller or I/O.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite

from application.service_charge_preparation_status import assess_charge_preparation
from application.manufacturer_finish_existing_owner import FinishExistingOwner
from application.recipe_session_lifecycle import RecipeSession
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.charge.programs.recipe_schema import recipe_content_digest


async def qualify_separate_finish_full_charge(
    *, battery, terminal_main: Mapping, current_review,
    finish_owner: FinishExistingOwner,
    finish_session: RecipeSession,
    finish_off_reference: str,
    finish_off_observed_at_s: float,
    independent_method_review: Callable,
    main_off_reference: str | None = None,
) -> ReviewedFullChargePreparation | None:
    """Original D18 type, never simply 'finish done = full SOC'.

    The independent reviewer must prove exact MAIN-FINISH chain, charge
    method and physical OFF from its own evidence record. It returns a
    separate qualifying source reference or nothing.
    """
    readiness=assess_charge_preparation(battery,terminal_main,current_review)
    if (readiness.status!="SEPARATE_FINISH_NOT_OBSERVED"
            or not isinstance(finish_owner,FinishExistingOwner)
            or not isinstance(finish_session,RecipeSession)
            or finish_session.restored_inactive is not False
            or finish_session.state.completed is not True
            or finish_session.state.pending is not None
            or finish_session.state.step is None
            or finish_session.state.step.step_index != len(finish_session.recipe.steps)
            or finish_session.state.step.recipe_digest!=finish_session.recipe.digest
            or recipe_content_digest(
                finish_session.recipe.recipe_id,finish_session.recipe.version,
                finish_session.recipe.steps)!=finish_session.recipe.digest
            or not finish_owner.endpoint_off_requested
            or finish_owner.endpoint_off_verified is not True
            or finish_owner.review != current_review.evidence.manufacturer_finish_review
            or finish_owner.review.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
            or finish_owner.battery_id!=battery.battery_id
            or finish_owner.session_id!=finish_session.identity.session_id
            or finish_owner.recipe_digest!=finish_session.recipe.digest
            or not isinstance(finish_off_reference,str)
            or not finish_off_reference.startswith("execution-port-off:")
            or type(finish_off_observed_at_s) not in (int,float)
            or not isfinite(finish_off_observed_at_s)
            or not callable(independent_method_review)):
        return None
    main_sid=terminal_main["v2_trace_session_id"]
    receipt=terminal_main["normal_terminal_off_observed_v1"]
    integrated=(finish_session.identity.session_id==main_sid)
    if integrated:
        # One original session has exactly one terminal DONE: AFTER FINISH.
        # Its saved R18 receipt belongs to final FINISH OFF, whereas MAIN
        # handoff OFF was observed earlier by the same ExecutionPort.
        # Never mistake a replayed terminal witness for the earlier one.
        if (not isinstance(main_off_reference,str)
                or not main_off_reference.startswith("execution-port-off:")
                or main_off_reference==finish_off_reference
                or receipt["off_witness"]!=finish_off_reference
                or receipt["observed_at_s"]!=finish_off_observed_at_s
                or not isinstance(finish_owner.physical_guard_source_reference,str)
                or not finish_owner.physical_guard_source_reference.startswith(
                    "physical-edge:")
                or finish_owner.terminal_off_witness_reference!=finish_off_reference
                or not (terminal_main["v2_trace_started_at"]
                        < finish_session.state.step.entered_at_s
                        <= finish_off_observed_at_s)):
            return None
        main_off=main_off_reference
    else:
        if (main_off_reference is not None
                or not (receipt["observed_at_s"]
                        < finish_session.state.step.entered_at_s
                        <= finish_off_observed_at_s)):
            return None
        main_off=receipt["off_witness"]
    response=independent_method_review(
        battery,finish_owner.review,main_sid,
        finish_session.identity.session_id,main_off,
        finish_off_reference,finish_off_observed_at_s)
    if hasattr(response,"__await__"):
        response=await response
    if (not isinstance(response,str) or not response.strip()
            or response!=response.strip()
            or response in (main_sid,finish_session.identity.session_id,
                            main_off,finish_off_reference,
                            finish_owner.review.evidence_reference)):
        return None
    result=ReviewedFullChargePreparation(
        battery_id=battery.battery_id,
        model_profile_reference=finish_owner.review.evidence_reference,
        charge_session_reference=main_sid,
        physical_off_reference=finish_off_reference,
        independent_review_reference=response,
        completed_at_s=float(finish_off_observed_at_s),
        model_profile_applicability_reviewed=True,
        model_charge_endpoint_reviewed=True,
        physical_off_independently_reviewed=True,
    )
    return result if result.valid_for(battery.battery_id) else None


__all__=["qualify_separate_finish_full_charge"]
