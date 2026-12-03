"""Read-only reviewed-domain/session/recipe binding for budget planning."""
from __future__ import annotations
from dataclasses import dataclass
from pb_domain import ChargeIntent, ChargeContext
from recipe_engine import select_recipe_envelope
from runtime.charge.evidence.service_assessment import RecoveryReview, SessionServiceReview
from runtime.charge.strategy.recovery_budget_ledger import BudgetPlan
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection
from runtime.charge.programs.recipe_schema import Recipe, parse_recipe
from runtime.safety.output_policy import SafetyPolicy
from battery_registry import latest_service_review


@dataclass(frozen=True)
class BudgetBindingCheck:
    valid: bool
    reason: str


async def check_budget_binding(plan: BudgetPlan, *, session_review: SessionServiceReview,
                               selected_recipe, selected_native, db=None) -> BudgetBindingCheck:
    """Check provenance only, never validate physical enforcement or grant START.

    No default plan, no automatic manufacture of reviewed phase limits.
    Require the complete recorded plan, not a caller-selected set of limits.
    This slice checks finite step recipes only; native stage coverage and
    enforceable physical containment remain separate admission requirements.
    """
    def deny(reason):
        return BudgetBindingCheck(False,reason)
    try:
        # Load-preview budgets are recorded for deterministic research
        # only; until BW600-FX A1-A7, no current battery review may turn
        # them into hardware admission even with a valid digest.
        if plan.mixed is not None:
            return deny("mixed_budget_production_requires_A1_A7")
        identity=plan.identity
        if not isinstance(session_review,SessionServiceReview) or (
            identity.session_id,identity.battery_id,identity.review_id,identity.recipe_scope)!=(
            session_review.session_id,session_review.battery_id,session_review.review_id,session_review.scope):
            return deny("budget_session_review_mismatch")
        if (selected_recipe is None)==(selected_native is None):
            return deny("budget_requires_one_pinned_recipe")
        if selected_native is not None:
            if not isinstance(selected_native,NativeRecipeSessionSelection):
                return deny("budget_recipe_invalid")
            pinned=NativeRecipeSessionSelection.from_document(selected_native.to_document())
            scope=f"native:{pinned.name}:{pinned.version}"
            digest=pinned.content_sha256
            if pinned.intent!=session_review.intent:
                return deny("budget_recipe_intent_mismatch")
        else:
            if not isinstance(selected_recipe,Recipe):
                return deny("budget_recipe_invalid")
            # Recompute the canonical digest from content, not merely the
            # Recipe object's cached digest. Hardware limits remain unchanged.
            safety=SafetyPolicy()
            pinned=parse_recipe({"id":selected_recipe.recipe_id,"version":selected_recipe.version,
                                "steps":list(selected_recipe.steps)},
                               max_voltage_v=safety.absolute_voltage_ceiling_v,
                               max_current_a=safety.absolute_current_ceiling_a)
            if pinned.digest!=selected_recipe.digest:
                return deny("budget_recipe_content_changed")
            scope=f"step:{pinned.recipe_id}:{pinned.version}"
            digest=pinned.digest
        if scope!=identity.recipe_scope or digest!=identity.recipe_digest:
            return deny("budget_recipe_identity_mismatch")
        record=await latest_service_review(
            identity.battery_id,db=db,
            intent=ChargeIntent(session_review.intent),
            recipe_scope=session_review.scope)
        if (record is None or not record.current or record.review_id!=identity.review_id
                or record.recipe_scope!=scope or record.intent.value!=session_review.intent
                or record.intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING)
                or record.evidence.assess(record.identity,record.intent) is not RecoveryReview.CANDIDATE_REVIEWED):
            return deny("budget_review_not_current")
        if selected_native is not None:
            from application.recipe_policy import chemistry_for_profile
            if chemistry_for_profile(pinned.profile) is not record.identity.chemistry:
                return deny("budget_recipe_chemistry_mismatch")
        domain=record.evidence.desulfation_domain
        reviewed=record.evidence.reviewed_budget
        if domain is None or reviewed is None:
            return deny("complete_reviewed_budget_missing")
        if reviewed.bind(identity)!=plan:
            return deny("budget_plan_differs_from_review")
        if selected_native is not None:
            # BEGIN may durably record a *complete* immutable Native research
            # plan, but it NEVER grants reserve/physical activation. The stage
            # inventory is the existing Native owner inventory, not arbitrary
            # labels supplied by a review. All physical proof remains HOLD.
            from runtime.charge.strategy.native_budget_coverage import (
                assess_native_budget_coverage,
            )
            coverage=assess_native_budget_coverage(reviewed)
            if (coverage.missing_phase_ids or coverage.unexpected_phase_ids
                    or coverage.incorrect_desulf_ids):
                return deny("native_budget_phase_coverage_unestablished")
            envelope=select_recipe_envelope(ChargeContext(
                identity=record.identity,intent=record.intent,
                condition=record.condition))
            if (plan.program.domain.max_voltage_v>envelope.voltage_ceiling_v
                    or plan.program.domain.max_current_a>max(
                        envelope.main_current_limit_a,envelope.hv_current_limit_a)):
                return deny("native_budget_program_outside_existing_envelope")
            for phase in plan.phases:
                hv=phase.phase_id in reviewed.desulfation_phase_ids
                ceiling_v=envelope.voltage_ceiling_v if hv else envelope.main_voltage_ceiling_v
                ceiling_i=envelope.hv_current_limit_a if hv else envelope.main_current_limit_a
                if (phase.limits.domain.max_voltage_v>ceiling_v
                        or phase.limits.domain.max_current_a>ceiling_i):
                    return deny("native_budget_phase_outside_existing_envelope")
                if hv and phase.limits.domain!=domain:
                    return deny("native_budget_desulf_domain_mismatch")
            # A complete plan still has unproven through-OFF, bounded Storage
            # and execution binding. This is a journal provenance result only.
            return BudgetBindingCheck(True,
                "complete_reviewed_native_plan_source_only_not_executable")
        from runtime.charge.programs.recipe_preflight import inspect_recipe
        if not inspect_recipe(pinned).admissible_structure or pinned.steps[0]["action"]!="set":
            return deny("budget_recipe_unbounded_or_not_startable")
        # The first ledger version settles each SET exposure at physical OFF.
        # Adjacent SETs would leave the previous exposure unresolved.
        if any(step["action"]=="set" and n>0 and pinned.steps[n-1]["action"]=="set"
               for n,step in enumerate(pinned.steps)):
            return deny("budget_contiguous_set_requires_shared_reservation")
        active={f"step:{n}":step for n,step in enumerate(pinned.steps) if step["action"]=="set"}
        if set(active)!={p.phase_id for p in plan.phases}:
            return deny("budget_active_step_coverage_mismatch")
        envelope=select_recipe_envelope(ChargeContext(identity=record.identity,
                                  intent=record.intent,condition=record.condition))
        if (domain.max_voltage_v>envelope.voltage_ceiling_v
                or domain.max_current_a>envelope.hv_current_limit_a):
            return deny("budget_domain_outside_existing_envelope")
        if (plan.program.domain.max_voltage_v>envelope.voltage_ceiling_v
                or plan.program.domain.max_current_a>max(envelope.main_current_limit_a,envelope.hv_current_limit_a)):
            return deny("budget_program_outside_existing_envelope")
        for phase in plan.phases:
            d=phase.limits.domain
            desulf=phase.phase_id in reviewed.desulfation_phase_ids
            ceiling_v=envelope.voltage_ceiling_v if desulf else envelope.main_voltage_ceiling_v
            ceiling_i=envelope.hv_current_limit_a if desulf else envelope.main_current_limit_a
            params=active[phase.phase_id]["params"]
            if (d.max_voltage_v>ceiling_v or d.max_current_a>ceiling_i
                    or params["voltage_v"]>d.max_voltage_v or params["current_a"]>d.max_current_a):
                return deny("budget_step_outside_reviewed_phase")
        # This is deliberately not a positive physical admission.
        return BudgetBindingCheck(True,"complete_reviewed_step_plan_identity_match_only")
    except Exception:
        return deny("budget_binding_unavailable")

def validate_reviewed_step_reservation(ledger, proposal, recipe):
    """Bind one reservation to the next actual immutable SET.

    The present step runner has no loops or re-entry. A new operation ID
    must not allow replay, skipping phases, or paying for less than the
    configured maximum SET duration. Actual physical containment remains
    independently required; this is only a structural lower bound.
    """
    active=[(f"step:{index}",step) for index,step in enumerate(recipe.steps)
            if step["action"]=="set"]
    consumed=len(ledger.entries)
    if consumed>=len(active) or proposal.phase_id!=active[consumed][0]:
        raise ValueError("budget_step_sequence_mismatch")
    step=active[consumed][1]
    from runtime.charge.programs.recipe_dispatch import propose_action
    from runtime.charge.programs.recipe_engine import StepDecision, StepState
    index=int(active[consumed][0].split(":")[1])
    expected=propose_action(recipe,StepDecision(
        StepState(recipe.digest,index,0.),False,False,"set",dict(step["params"])))
    if proposal.operation_id!=expected.action_id:
        raise ValueError("budget_action_identity_mismatch")
    params=step["params"]
    if (proposal.enforced_voltage_upper_v<params["voltage_v"]
            or proposal.enforced_current_upper_a<params["current_a"]):
        raise ValueError("budget_enforced_bound_below_recipe_target")
    duration=step["until"].get("after_seconds",step.get("timeout_seconds"))
    if duration is None or proposal.through_off_upper_s<=duration:
        raise ValueError("budget_reservation_omits_step_or_off_margin")
