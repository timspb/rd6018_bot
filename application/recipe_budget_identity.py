"""Mandatory budget context once the existing runner has been bound."""
from dataclasses import replace
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
from application.recovery_budget_runner import ReviewedRecipeBudget


def bind_or_verify_budget(session, reviewed_budget):
    """Bind only before progress, never attach or discard a budget mid-session."""
    identity=session.state.budget_identity
    if reviewed_budget is None:
        if identity is not None:
            raise ValueError("reviewed_budget_context_missing")
        return session
    if not isinstance(reviewed_budget,ReviewedRecipeBudget):
        raise ValueError("reviewed_budget_context_invalid")
    proposed=reviewed_budget.identity
    review=reviewed_budget.review
    if (not isinstance(proposed,BudgetIdentity)
            or proposed.session_id!=session.identity.session_id
            or proposed.recipe_digest!=session.recipe.digest
            or proposed.recipe_scope!=f"step:{session.recipe.recipe_id}:{session.recipe.version}"
            or (review.session_id,review.battery_id,review.review_id,review.scope)!=(
                proposed.session_id,proposed.battery_id,proposed.review_id,proposed.recipe_scope)):
        raise ValueError("reviewed_budget_context_mismatch")
    if identity is not None:
        if proposed!=identity:
            raise ValueError("reviewed_budget_identity_changed")
        return session
    if session.state!=RunnerState():
        raise ValueError("reviewed_budget_cannot_bind_after_progress")
    return replace(session,state=replace(session.state,budget_identity=proposed))
