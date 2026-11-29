"""Reserve a real runner SET before its existing ExecutionPort handoff.

No physical containment proof producer and no alternate hardware owner.
The caller supplies independently established bounds; this adapter neither
derives bounds from setpoints nor admits a research START.
"""
from __future__ import annotations
from runtime.charge.programs.recipe_dispatch import PendingAction, propose_action
from runtime.charge.programs.recipe_engine import StepDecision, StepState
from runtime.charge.strategy.recovery_budget_ledger import ExposureReservation
from application.recovery_budget_store import reserve_reviewed_budget


async def reserve_pending_set(*, session, pending, identity, expected_revision,
                              session_review, state_path, elapsed, through_off_upper_s,
                              enforced_voltage_upper_v, enforced_current_upper_a,
                              bounds_reference):
    recipe=session.recipe
    if (session.restored_inactive or session.identity.session_id!=identity.session_id
            or not isinstance(pending,PendingAction) or pending.operation!="set"
            or pending.recipe_digest!=recipe.digest or recipe.digest!=identity.recipe_digest
            or session.state.pending!=pending or session.state.step is None
            or session.state.step.recipe_digest!=recipe.digest
            or session.state.step.step_index!=pending.step_index
            or type(pending.step_index) is not int
            or not 0<=pending.step_index<len(recipe.steps)):
        raise ValueError("budget_runner_identity_mismatch")
    from runtime.charge.programs.recipe_runner_store import load_runner
    if load_runner(state_path,recipe)!=session.state:
        raise ValueError("budget_runner_durable_state_mismatch")
    step=recipe.steps[pending.step_index]
    if step["action"]!="set":
        raise ValueError("budget_runner_step_mismatch")
    expected=propose_action(recipe,StepDecision(StepState(recipe.digest,pending.step_index,0.),
                                               False,False,"set",dict(step["params"])))
    if pending!=expected:
        raise ValueError("budget_runner_action_mismatch")
    proposal=ExposureReservation(pending.action_id,f"step:{pending.step_index}",elapsed,
        through_off_upper_s,enforced_voltage_upper_v,enforced_current_upper_a,bounds_reference)
    return await reserve_reviewed_budget(identity,expected_revision,proposal,
        session_review=session_review,selected_recipe=recipe)
