"""D08 operator authoring of one complete *review document*, not START.

Uses the existing immutable NativeRecipeDraftLibrary and append-only
battery_service_reviews. Numeric domains are reviewed limits, not physical
containment evidence or an executable exposure budget. The existing START
and native phase-coverage gates deliberately remain independent and closed.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import Any

from pb_domain import ChargeIntent, ChargeContext
from runtime.charge.evidence.service_assessment import RecoveryReview
from runtime.charge.evidence.reviewed_budget_plan import reviewed_budget_from_document
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_session import select_native_recipe_version
from application.recipe_policy import chemistry_for_profile
from recipe_engine import select_recipe_envelope


@dataclass(frozen=True)
class NativeBudgetReviewResult:
    battery_id: str
    review_id: int
    recipe_digest: str
    admission_blockers: tuple[str, ...] = ()


async def record_native_budget_review(*, battery_id: str,
                                      budget_document: dict,
                                      native_library: NativeRecipeDraftLibrary,
                                      reviewed_at: float,
                                      session_active: bool) -> NativeBudgetReviewResult:
    """Append a typed budget review with immutable native recipe provenance.

    This is not a new experiment grant, estimator, authorizer or physical
    execution path. It MUST NOT weaken START's numeric-domain fail-closed gate.
    """
    if session_active is not False:
        raise ValueError("native_budget_review_requires_inactive_session")
    if (not isinstance(battery_id,str) or not battery_id.strip()
            or not isinstance(native_library,NativeRecipeDraftLibrary)
            or type(reviewed_at) not in (int,float)
            or not math.isfinite(reviewed_at) or reviewed_at<=0):
        raise ValueError("native_budget_review_input_invalid")
    plan=reviewed_budget_from_document(budget_document)
    if plan.mixed is not None:
        raise ValueError("native_budget_review_disallows_mixed_preview")
    from battery_registry import latest_service_review,record_service_review
    record=await latest_service_review(battery_id)
    if (record is None or record.current is not True
            or record.identity.battery_id != battery_id
            or record.intent not in {ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING}
            or record.evidence.assess(record.identity,record.intent)
               is not RecoveryReview.CANDIDATE_REVIEWED
            or reviewed_at <= record.reviewed_at):
        raise ValueError("native_budget_review_requires_current_recovery_method")
    scope=record.recipe_scope.split(":")
    if (len(scope)!=3 or scope[0]!="native" or not scope[1]
            or not scope[2].isascii() or not scope[2].isdigit()
            or int(scope[2])<=0 or str(int(scope[2]))!=scope[2]):
        raise ValueError("native_budget_review_requires_pinned_recipe_version")
    from runtime.charge.programs.native_recipe_catalog import PROFILES
    try:
        profile=next(p for p in PROFILES if chemistry_for_profile(p) is record.identity.chemistry)
    except StopIteration as exc:
        raise ValueError("native_budget_review_chemistry_unsupported") from exc
    pinned=select_native_recipe_version(native_library,scope[1],int(scope[2]),
                                        profile=profile,intent=record.intent)
    if plan.recipe_digest!=pinned.content_sha256:
        raise ValueError("native_budget_review_recipe_digest_mismatch")
    evidence=record.evidence
    if evidence.desulfation_domain is None or not evidence.method_reference.strip():
        raise ValueError("native_budget_review_requires_scientific_domain")
    if any(p.limits.domain!=evidence.desulfation_domain
           for p in plan.phases if p.phase_id in plan.desulfation_phase_ids):
        raise ValueError("native_budget_review_desulf_domain_mismatch")
    envelope=select_recipe_envelope(ChargeContext(
        identity=record.identity,intent=record.intent,condition=record.condition))
    if (plan.program.domain.max_voltage_v>envelope.voltage_ceiling_v
            or plan.program.domain.max_current_a>max(
                envelope.main_current_limit_a,envelope.hv_current_limit_a)):
        raise ValueError("native_budget_review_program_outside_existing_envelope")
    for phase in plan.phases:
        hv=phase.phase_id in plan.desulfation_phase_ids
        if (phase.limits.domain.max_voltage_v>(envelope.voltage_ceiling_v if hv else envelope.main_voltage_ceiling_v)
                or phase.limits.domain.max_current_a>(envelope.hv_current_limit_a if hv else envelope.main_current_limit_a)):
            raise ValueError("native_budget_review_phase_outside_existing_envelope")
    # Changing the plan invalidates the previously selected P11 independent
    # reason: the operator must review/record that decision separately.
    candidate=replace(evidence,reviewed_budget=plan,p11_diagnostic_off_reference="")
    new_id=await record_service_review(
        battery_id,intent=record.intent,recipe_scope=record.recipe_scope,
        evidence=candidate,reviewed_at=reviewed_at,
        expected_latest_review_id=record.review_id)
    from runtime.charge.strategy.native_budget_coverage import assess_native_budget_coverage
    coverage = assess_native_budget_coverage(plan)
    return NativeBudgetReviewResult(
        battery_id,new_id,pinned.content_sha256,coverage.blockers)


__all__=["NativeBudgetReviewResult","record_native_budget_review"]
