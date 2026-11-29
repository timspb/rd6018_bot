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
                               selected_recipe, selected_native) -> BudgetBindingCheck:
    """Check provenance only, never validate physical enforcement or grant START.

    No default plan, no automatic manufacture of reviewed phase limits.
    Current service review documents only the DESULF domain; the complete
    phase/program plan still needs independent review and physical bounds.
    """
    def deny(reason):
        return BudgetBindingCheck(False,reason)
    try:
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
        record=await latest_service_review(identity.battery_id)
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
        phase=next((p for p in plan.phases if p.phase_id=="desulf"),None)
        if domain is None or phase is None or phase.limits.domain!=domain:
            return deny("budget_desulf_domain_mismatch")
        envelope=select_recipe_envelope(ChargeContext(identity=record.identity,
                                  intent=record.intent,condition=record.condition))
        if (domain.max_voltage_v>envelope.voltage_ceiling_v
                or domain.max_current_a>envelope.hv_current_limit_a):
            return deny("budget_domain_outside_existing_envelope")
        # This is deliberately not a positive physical admission.
        return BudgetBindingCheck(True,"desulf_review_and_recipe_identity_match_only")
    except Exception:
        return deny("budget_binding_unavailable")
