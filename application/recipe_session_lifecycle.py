"""Opt-in lifecycle for user recipes, isolated from legacy charge modes.

No registration in production loop, no physical START, no automatic resume.
A caller must own charge-session admission and provide its existing ExecutionPort.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping, Callable
from pathlib import Path

from application.recipe_execution_adapter import (
    RecipeExecutionIdentity, execute_recipe_action,
)
from runtime.charge.programs.recipe_dispatch import ActionReceipt
from runtime.charge.programs.recipe_runner import RunnerState, confirm, tick
from runtime.charge.programs.recipe_schema import Recipe
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.charge.programs.recipe_runner_store import save_runner, load_runner
from runtime.charge.programs.recipe_journal import append_event
from runtime.charge.programs.recipe_measurements import record_measurement
from application.execution_intent.models import SafetyContext
from application.recovery_budget_runner import ReviewedRecipeBudget
from runtime.charge.programs.recipe_journal import read_events


@dataclass(frozen=True)
class RecipeSession:
    recipe: Recipe
    identity: RecipeExecutionIdentity
    state: RunnerState = RunnerState()
    restored_inactive: bool = False


async def advance_recipe_session(
    session: RecipeSession, *, port: Any, now_s: float,
    measurements: Mapping[str, float], safety_context: SafetyContext,
    recipe_voltage_ceiling_v: float | None = None,
    persist_state: Callable[[RunnerState], None] | None = None,
    reviewed_budget: ReviewedRecipeBudget | None = None,
    budget_state_path: str | Path | None = None,
    strict_off_proof: bool = False,
) -> tuple[RecipeSession, ActionReceipt | None]:
    """Advance one step through canonical port; never perform START."""
    if session.restored_inactive:
        raise RuntimeError("restored session must not resume hardware automatically")
    if not session.identity.session_id or not session.identity.trace_id:
        raise PermissionError("missing existing session identity")
    from application.recipe_budget_identity import bind_or_verify_budget
    session=bind_or_verify_budget(session,reviewed_budget)
    report = inspect_recipe(session.recipe)
    if not report.admissible_structure:
        raise ValueError("recipe preflight failed: " + "; ".join(report.problems))
    result = tick(session.recipe, session.state, now_s=now_s,
                  measurements=measurements)
    # Never delay an already-proposed OFF for a budget read or clock failure.
    # The enclosing existing session owner contains on exceptions.
    if reviewed_budget is not None and (result.command is None or result.command.operation!="off"):
        await reviewed_budget.check_tick(session)
    if result.command is None:
        return RecipeSession(session.recipe, session.identity, result.state,
                             session.restored_inactive), None
    # Never blindly resend a command whose physical execution is uncertain.
    # This includes restoring a previously pending step after interruption.
    if session.state.pending is not None:
        raise RuntimeError("pending hardware action needs owner reconciliation")
    # Write-ahead pending state must survive process loss before physical I/O.
    if persist_state is None:
        raise RuntimeError("durable write-ahead state required for recipe hardware commands")
    persist_state(result.state)
    if reviewed_budget is not None and result.command.operation=="set":
        if budget_state_path is None:
            raise RuntimeError("reviewed budget requires durable runner path")
        await reviewed_budget.before_set(replace(session,state=result.state),budget_state_path)
    captured=[]
    options={}
    if reviewed_budget is not None and result.command.operation=="off" and reviewed_budget.off_clock is not None:
        options["on_verified_off_observed"]=captured.append
    receipt = await execute_recipe_action(
        port=port, pending=result.command, identity=session.identity,
        safety_context=safety_context, recipe_voltage_ceiling_v=recipe_voltage_ceiling_v,
        strict_off_proof=strict_off_proof, **options,
    )
    if reviewed_budget is not None and result.command.operation=="off":
        await reviewed_budget.after_off(replace(session,state=result.state),receipt,
                                        captured=captured[0] if len(captured)==1 else None)
    next_state = confirm(result.state, receipt, confirmed_at_s=now_s)
    persist_state(next_state)
    if reviewed_budget is not None and next_state.completed:
        await reviewed_budget.retire_if_completed(
            replace(session,state=next_state),receipt)
    return RecipeSession(session.recipe, session.identity, next_state,
                         session.restored_inactive), receipt


def restore_recipe_session(*, recipe: Recipe,
                           identity: RecipeExecutionIdentity,
                           state: RunnerState) -> RecipeSession:
    """Restore only as inactive; explicit new owner admission is required."""
    if state.step is not None and state.step.recipe_digest != recipe.digest:
        raise ValueError("saved recipe mismatch")
    return RecipeSession(recipe, identity, state, True)


async def advance_durable_recipe_session(
    session: RecipeSession, *, port: Any, now_s: float,
    measurements: Mapping[str, float], safety_context: SafetyContext,
    recipe_voltage_ceiling_v: float | None = None,
    state_path: str | Path, journal_path: str | Path | None = None,
    measurement_path: str | Path | None = None,
    reviewed_budget: ReviewedRecipeBudget | None = None,
    strict_off_proof: bool = False,
) -> tuple[RecipeSession, ActionReceipt | None]:
    """Use the concrete fsynced runner store, not an unverified callback."""
    path = Path(state_path)
    # A reviewed budget must also observe the durable STOP no-replay fence.
    if reviewed_budget is not None and journal_path is None:
        raise RuntimeError("reviewed budget requires durable STOP journal")
    if journal_path is not None and Path(journal_path).exists():
        if any(event.get("event") == "STOP_REQUESTED"
               and event.get("session") == session.identity.session_id
               and event.get("digest") == session.recipe.digest
               for event in read_events(journal_path)):
            raise RuntimeError("recipe stop already requested; replay prohibited")
    if path.exists():
        saved = load_runner(path, session.recipe)
        if saved != session.state:
            raise RuntimeError("runner state differs from durable record")
    elif session.state != RunnerState():
        raise RuntimeError("progress exists without durable record")
    if measurement_path is not None:
        try:
            record_measurement(
                measurement_path, recipe=session.recipe,
                session_id=session.identity.session_id,
                timestamp_s=now_s, values=measurements,
            )
        except ValueError as exc:
            from runtime.charge.programs.recipe_engine import RecipeStepStop
            raise RecipeStepStop("DATA_INVALID") from exc
    def persist(state: RunnerState) -> None:
        save_runner(path, session.recipe, state)
        if journal_path is not None and state.pending is not None:
            append_event(journal_path, session_id=session.identity.session_id,
                         recipe_id=session.recipe.recipe_id, version=session.recipe.version,
                         digest=session.recipe.digest, event="PENDING",
                         action_id=state.pending.action_id)
    try:
        updated, receipt = await advance_recipe_session(
            session, port=port, now_s=now_s, measurements=measurements,
            safety_context=safety_context, recipe_voltage_ceiling_v=recipe_voltage_ceiling_v,
            persist_state=persist,
            reviewed_budget=reviewed_budget,budget_state_path=path,
            strict_off_proof=strict_off_proof,
        )
    except Exception as exc:
        if journal_path is not None and path.exists():
            saved = load_runner(path, session.recipe)
            if saved.pending is not None:
                append_event(journal_path, session_id=session.identity.session_id,
                             recipe_id=session.recipe.recipe_id, version=session.recipe.version,
                             digest=session.recipe.digest, event="INTERRUPTED",
                             action_id=saved.pending.action_id, detail=type(exc).__name__)
        raise
    if journal_path is not None and receipt is not None:
        append_event(journal_path, session_id=session.identity.session_id,
                     recipe_id=session.recipe.recipe_id, version=session.recipe.version,
                     digest=session.recipe.digest,
                     event="VERIFIED" if receipt.verified else "UNVERIFIED",
                     action_id=receipt.action_id)
        # One positive, owner-authored *recipe* terminal event. This means
        # the last OFF action was actually verified by the existing port,
        # not that SOC, chemical recovery or operational fitness was proven.
        if (updated.state.completed and updated.state.pending is None
                and receipt.verified and receipt.output_off):
            append_event(journal_path, session_id=session.identity.session_id,
                         recipe_id=session.recipe.recipe_id,
                         version=session.recipe.version,
                         digest=session.recipe.digest, event="COMPLETE",
                         action_id=receipt.action_id,
                         detail="recipe_terminal_off_verified")
    return updated, receipt


async def request_durable_recipe_stop(session: RecipeSession, *, reason: str,
                                      state_path: str | Path,
                                      journal_path: str | Path,
                                      reviewed_budget: ReviewedRecipeBudget | None = None) -> bool:
    """Record STOP independently of the physical owner's OFF request.

    The physical owner must request STOP/OFF first or independently: this
    observer must never be awaited as a prerequisite for physical containment.
    STOP_REQUESTED fences future recipe commands even if budget HALT is
    interrupted. Pending exposure is not erased, and HALT may be retried.
    """
    if not isinstance(reason, str) or not reason.strip() or not session.identity.session_id:
        raise ValueError("recipe stop identity and reason required")
    path = Path(state_path)
    if path.exists():
        saved = load_runner(path, session.recipe)
        if saved != session.state:
            raise RuntimeError("runner state differs from durable record")
    elif (session.state.step is not None or session.state.pending is not None
          or session.state.completed or session.state.terminal_pending):
        raise RuntimeError("progress exists without durable record")
    journal = Path(journal_path)
    events = read_events(journal) if journal.exists() else []
    matched = [e for e in events if e.get("session") == session.identity.session_id
               and e.get("digest") == session.recipe.digest]
    already = any(e.get("event") == "STOP_REQUESTED" for e in matched)
    if not already:
        append_event(journal, session_id=session.identity.session_id,
                     recipe_id=session.recipe.recipe_id, version=session.recipe.version,
                     digest=session.recipe.digest, event="STOP_REQUESTED",
                     action_id=session.state.pending.action_id if session.state.pending else None,
                     detail=reason.strip())
    if reviewed_budget is not None:
        # The stop fence was committed before consulting the optional budget.
        # An interrupted HALT is retried on subsequent idempotent STOP calls.
        import logging
        try:
            from application.recipe_budget_identity import bind_or_verify_budget
            from application.recovery_budget_store import read_budget, halt_budget
            from runtime.charge.strategy.recovery_budget_ledger import BudgetHalt
            bind_or_verify_budget(session, reviewed_budget)
            revision, ledger = await read_budget(reviewed_budget.identity)
            if ledger.halt is None and ledger.retirement is None:
                await halt_budget(reviewed_budget.identity, revision, BudgetHalt(reason.strip()))
        except Exception:
            # No false assertion of physical OFF or resolved budget on failure.
            logging.getLogger(__name__).exception("Recipe STOP budget HALT unresolved")
    return not already


def restore_durable_recipe_session(*, recipe: Recipe,
                                   identity: RecipeExecutionIdentity,
                                   state_path: str | Path) -> RecipeSession:
    """Restore as inactive; any pending action remains unresolved."""
    state = load_runner(state_path, recipe)
    return restore_recipe_session(recipe=recipe, identity=identity, state=state)
