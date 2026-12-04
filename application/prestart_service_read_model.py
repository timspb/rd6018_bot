"""Read-only pre-START registry/history projection for the existing service policy.

This adapter never owns diagnostics, a clock, charging state or execution.
Registry facts can inform assessment but never prove current charge need,
SOC, CCA, safe active diagnostics or recovery authorization on their own.
"""
from __future__ import annotations

from dataclasses import replace
import logging
from typing import Any

from pb_domain import BatteryIdentity, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, RecoveryReview, ServiceObservation, ServiceAssessment,
    ServiceStrategy, assess_initial_service,
)

logger = logging.getLogger(__name__)


def _unknown(battery: BatteryIdentity, observation: ServiceObservation,
             reason: str) -> ServiceAssessment:
    answer = assess_initial_service(
        battery=battery, observation=observation,
        function=FunctionalAssessment.UNKNOWN,
    )
    return replace(answer, reasons=answer.reasons + (reason,))


async def load_initial_service_assessment(*, battery: BatteryIdentity,
                                          observation: ServiceObservation,
                                          registry: Any = None) -> ServiceAssessment:
    """Read current existing registry/review/cycle owners before recipe choice.

    Recorded capacity, Ri or an old charge cycle cannot imply functional
    adequacy or a charge requirement without a comparable evaluated protocol.
    A superseded review supplies no diagnostic decision. Database failures
    are an explicitly UNKNOWN analytical result, never an OFF/START dependency.
    """
    if registry is None:
        import battery_registry as registry
    try:
        record = await registry.get_battery(battery.battery_id)
        if record is None:
            return _unknown(battery, observation, "battery_registry_record_missing")
        if record.identity != battery:
            return _unknown(battery, observation, "battery_identity_registry_mismatch")
        review = await registry.latest_service_review(battery.battery_id)
        cycles = await registry.list_recovery_cycles(battery.battery_id, limit=3)
    except Exception:
        logger.debug("Pre-START registry observations unavailable", exc_info=True)
        return _unknown(battery, observation, "battery_registry_unavailable")

    # D34.36: consume already stored battery-specific measurements BEFORE
    # suggesting another physical D01 click. Never reclassify an archived
    # Native reading as fresh telemetry or grant hardware admission.
    stored_d01=None
    sg_items=()
    dynamic_probes=()
    try:
        from battery_diagnostics_d01_store import latest_passive_rd_d01
        stored_d01=await latest_passive_rd_d01(battery.battery_id)
    except Exception:
        logger.debug("D01 history unavailable",exc_info=True)
    if stored_d01 is not None and (
            (stored_d01.battery_instance_id
             and stored_d01.battery_instance_id!=record.instance_id)
            or (not stored_d01.battery_instance_id
                and stored_d01.registry_snapshot!=record.registry_snapshot)):
        stored_d01=None
    if stored_d01 is not None and not observation.fresh:
        observation=ServiceObservation(
            stored_d01.voltage_v,stored_d01.current_a,
            stored_d01.external_temp_c,"stored_native_rd_output_off",
            "battery:d01:"+(
                stored_d01.reading_identity
                or str(stored_d01.source_stamp_s)),
            False)
    try:
        from battery_diagnostics_store import (
            list_specific_gravity,list_dynamic_loop_probes,
        )
        sg_items=tuple(await list_specific_gravity(
            battery.battery_id,limit=3))
        dynamic_probes=tuple(await list_dynamic_loop_probes(
            battery.battery_id,limit=3))
    except Exception:
        logger.debug("Original SG/dynamic history unavailable",exc_info=True)
    if sg_items:
        observation=replace(
            observation,
            specific_gravity_reference=(
                f"battery:sg:{battery.battery_id}:"
                f"{sg_items[-1].measured_at}"))
    completed = tuple(c for c in cycles if c.completed_at is not None)
    references = tuple(
        f"registry:recovery_cycle:{battery.battery_id}:{c.started_at}"
        for c in completed
    )
    recovery_review = RecoveryReview.NOT_REQUESTED
    recovery_review_admitted = False
    recovery_method_reference = ""
    if (review is not None and review.current
            and review.identity == battery):
        evidence = review.evidence
        # A reviewed recovery method must become visible in the actual
        # registered-battery workflow. Do not infer it from voltage, Ah,
        # selected goal, or old charge history. Require the existing
        # independently documented treatment domain AND bounded plan.
        if (review.intent in (ChargeIntent.RECOVERY, ChargeIntent.CONDITIONING)
                and evidence.desulfation_domain is not None
                and evidence.reviewed_budget is not None
                and evidence.method_reference.strip()
                and evidence.domain_reference.strip()):
            recovery_review = evidence.assess(battery, review.intent)
            recovery_review_admitted = (
                recovery_review is RecoveryReview.CANDIDATE_REVIEWED
            )
            if recovery_review_admitted:
                recovery_method_reference = evidence.method_reference
        function = evidence.function
        function_reference = evidence.function_reference
        dangerous_defect = evidence.dangerous_defect
        defect_reference = evidence.defect_reference
        ordinary_charge_needed = evidence.ordinary_charge_needed
        charge_need_reference = evidence.charge_need_reference
        history_reference = evidence.history_reference or (
            references[-1] if references else ""
        )
        latest_ref = f"registry:service_review:{review.review_id}"
    else:
        function = FunctionalAssessment.UNKNOWN
        function_reference = ""
        dangerous_defect = None
        defect_reference = ""
        ordinary_charge_needed = None
        charge_need_reference = ""
        history_reference = references[-1] if references else ""
        latest_ref = ""

    # Only independently referenced CURRENT registry conclusions may be
    # used with an archival or missing Native snapshot. Raw U/I/T, lifecycle
    # Ah/CCA and old cycles NEVER upgrade stale telemetry into that proof.
    reviewed_evidence_current=bool(
        latest_ref and (
            (dangerous_defect is True and defect_reference)
            or (ordinary_charge_needed is True and charge_need_reference)
            or (function is FunctionalAssessment.ADEQUATE
                and function_reference and ordinary_charge_needed is False)
            or (recovery_review_admitted and recovery_method_reference)
        ))
    result = assess_initial_service(
        battery=battery, observation=observation,
        function=function,
        function_reference=function_reference,
        history_reference=history_reference,
        dangerous_defect=dangerous_defect,
        defect_reference=defect_reference,
        # Only a current independently referenced decision supplies charge need.
        # Historic cycles and capacity estimates cannot establish it.
        ordinary_charge_needed=ordinary_charge_needed,
        recovery_review=recovery_review,
        recovery_admitted=recovery_review_admitted,
        reviewed_evidence_current=reviewed_evidence_current,
    )
    facts = result.facts
    if latest_ref:
        facts += ("current_service_review_recorded",)
    if charge_need_reference:
        facts += ("charge_need_independently_assessed",)
    if completed:
        facts += ("completed_recovery_history_recorded",)
    comparison_effect = "UNKNOWN"
    comparison_reason = ""
    comparison_interval = None
    post_service_action = ""
    post_service_reason = ""
    if latest_ref:
        try:
            from application.service_functional_review import project_review_functional_comparison
            matched = project_review_functional_comparison(review=review, battery=battery)
            if matched is not None:
                evaluated = matched.assessment
                from runtime.charge.evidence.post_service_recommendation import recommend_after_service
                recommendation = recommend_after_service(evaluated)
                post_service_action = recommendation.next_action.value
                post_service_reason = recommendation.reason
                comparison_effect = evaluated.functional.effect.value
                comparison_reason = evaluated.reason
                if evaluated.comparable:
                    facts += ("qualified_functional_pair_recorded",)
                    comparison_interval = (evaluated.gain_lower, evaluated.gain_upper)
                else:
                    facts += ("functional_pair_not_comparable",)
        except Exception:
            logger.warning("Independent functional comparison invalid", exc_info=True)
            comparison_reason = "functional_comparison_analysis_unavailable"
    if stored_d01 is not None:
        facts += ("original_native_rd_d01_history_recorded",)
    if sg_items:
        facts += ("battery_specific_gravity_history_recorded",)
        # Reuse the existing SG assessment; imbalance is a question for
        # investigation, not a diagnosis of internal short circuit.
        from battery_diagnostics import assess_specific_gravity
        sg=assess_specific_gravity(sg_items[-1])
        if sg.reason=="cell_specific_gravity_imbalance":
            facts += ("original_sg_cell_imbalance_requires_verification",)
    if dynamic_probes:
        facts += ("original_dynamic_loop_probe_recorded_not_battery_R",)
    # A completed service event and a later D01 wall timestamp only prove
    # elapsed calendar time. External load and a qualified unloaded REST
    # remain UNKNOWN unless independently documented elsewhere.
    if (stored_d01 is not None and completed
            and stored_d01.measured_at_s>=completed[-1].completed_at):
        facts += ("service_to_d01_elapsed_calendar_time_only",)
    if record.lifecycle.measured_capacity_ah is not None:
        facts += ("capacity_estimate_recorded_method_unverified",)
    if record.lifecycle.internal_resistance_mohm is not None:
        facts += ("resistance_estimate_recorded_method_unverified",)
    reasons = result.reasons
    if review is not None and not latest_ref:
        reasons += ("stale_or_mismatched_review_not_used",)
    # A stored STOP is an advisory assessment only. Independent physical
    # protections and the existing START authority remain unchanged.
    return replace(result, facts=facts, reasons=reasons,
                   recovery_method_reference=(
                       recovery_method_reference
                       if result.strategy is ServiceStrategy.RECOVERY_REVIEW else ""),
                   charge_need_reference=charge_need_reference,
                   comparison_effect=comparison_effect,
                   comparison_reason=comparison_reason,
                   comparison_gain_interval=comparison_interval,
                   post_service_next_action=post_service_action,
                   post_service_reason=post_service_reason)
