"""Advance a recipe within the already-owned production charging session.

This is a callable adapter, not a new loop, START path, or session owner.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from application.execution_intent.models import SafetyContext
from application.recipe_execution_adapter import RecipeExecutionIdentity
from runtime.charge.programs.recipe_preflight import inspect_recipe
from application.recipe_session_lifecycle import (
    RecipeSession, advance_durable_recipe_session,
)
from runtime.charge.programs.recipe_runner import tick


@dataclass
class ExistingRecipeBinding:
    session: RecipeSession
    port: Any
    safety_context: SafetyContext
    voltage_ceiling_v: float
    state_path: str | Path
    journal_path: str | Path | None = None
    measurement_path: str | Path | None = None
    reviewed_budget: Any = None
    # Existing owner cursor, process-local. A restored recipe is inactive;
    # this cursor never licenses an auto-resume after restart.
    pause_native_cursor: tuple[int, float] | None = None
    # Reviewed FINISH uses the SAME recipe owner, not a second controller.
    # No production start producer exists before physical FINISH qualification.
    manufacturer_finish_owner: Any = None


def prepare_existing_recipe_binding(*, catalog, recipe_id: str, version: int,
                                    port: Any, identity: RecipeExecutionIdentity,
                                    safety_context: SafetyContext, voltage_ceiling_v: float,
                                    state_path: str | Path,
                                    recipe: Any | None = None,
                                    journal_path: str | Path | None = None,
                                    measurement_path: str | Path | None = None) -> ExistingRecipeBinding:
    """Resolve immutable version under an already-successful START owner.

    Only prepares a binding. Caller decides when it becomes authoritative;
    this operation never enables hardware or changes active stages.
    """
    recipe = recipe if recipe is not None else catalog.library.load(recipe_id, version)
    if (recipe.recipe_id, recipe.version) != (recipe_id, version):
        raise ValueError("selected recipe identity mismatch")
    report = inspect_recipe(recipe)
    if not report.admissible_structure:
        raise ValueError('; '.join(report.problems))
    if not identity.session_id or not identity.trace_id:
        raise ValueError('existing START identity required')
    if not isinstance(safety_context, SafetyContext):
        raise ValueError('START safety context required')
    if not voltage_ceiling_v > 0:
        raise ValueError('invalid active session ceiling')
    for step in recipe.steps:
        if step['action'] == 'set' and step['params']['voltage_v'] > voltage_ceiling_v:
            raise ValueError('recipe exceeds active session voltage ceiling')
    if Path(state_path).exists():
        raise ValueError('runner state already exists; no automatic takeover')
    return ExistingRecipeBinding(RecipeSession(recipe, identity), port, safety_context,
                                 voltage_ceiling_v, state_path, journal_path,
                                 measurement_path)


async def advance_in_existing_session(
    session: RecipeSession, *, host: Any, port: Any,
    now_s: float, measurements: Mapping[str, float],
    safety_context: SafetyContext, voltage_ceiling_v: float,
    state_path: str | Path, journal_path: str | Path | None = None,
    measurement_path: str | Path | None = None,
    reviewed_budget=None, strict_off_proof: bool = False,
):
    """Use production V/I caps for SET, with caller's actual recipe envelope.

    The existing session owner must provide identity, safety context, and
    voltage ceiling. Pending actions cannot be replayed on invocation.
    """
    if session.restored_inactive:
        raise RuntimeError("restored recipe session cannot execute")
    if session.state.pending is not None:
        raise RuntimeError("pending hardware action requires reconciliation")
    proposal = tick(session.recipe, session.state, now_s=now_s,
                    measurements=measurements).command
    if proposal is not None and proposal.operation == "set":
        requested_voltage = float(proposal.parameters["voltage_v"])
        if requested_voltage > float(voltage_ceiling_v):
            raise ValueError("recipe target exceeds active session voltage ceiling")
    requested_current = (float(proposal.parameters["current_a"])
                         if proposal is not None and proposal.operation == "set" else None)
    if requested_current is not None:
        capped = float(host._cap_current(requested_current))
        if capped <= 0 or capped < requested_current:
            raise ValueError("recipe target exceeds existing current cap")
    return await advance_durable_recipe_session(
        session, port=port, now_s=now_s, measurements=measurements,
        safety_context=safety_context, recipe_voltage_ceiling_v=float(voltage_ceiling_v),
        state_path=state_path, journal_path=journal_path,
        measurement_path=measurement_path,reviewed_budget=reviewed_budget,
        strict_off_proof=strict_off_proof,
    )


def verify_recipe_pause(live: Mapping[str, Any], output_is_on: Any, *,
                        now_monotonic: float,
                        previous: tuple[int,float] | None = None,
                        after_monotonic: float | None = None) -> tuple[int,float]:
    """An OFF/WAIT phase requires current Native R18 evidence on every tick."""
    from rd6018_telemetry import DEFAULT_CRITICAL_MAX_AGE_S, finite_float
    from runtime.charge.evidence.trace_context import normalize_output_on
    from runtime.charge.programs.recipe_engine import RecipeStepStop

    meta = live.get("_meta")
    item = meta.get("output_state_code_v2") if isinstance(meta, Mapping) else None
    if not isinstance(item, Mapping):
        raise RecipeStepStop("DATA_INVALID")
    stamp = finite_float(item.get("subscription_timestamp_monotonic"))
    code = finite_float(live.get("output_state_code_v2"))
    if (item.get("source") != "esp_native_api"
            or item.get("source_key") != "output_state_code_v2"
            or item.get("native_type") != "SensorState"
            or item.get("status") != "ok"
            or type(item.get("connection_generation")) is not int
            or stamp is None or not 0 <= now_monotonic-stamp <= DEFAULT_CRITICAL_MAX_AGE_S
            or code not in (0., 1.)):
        raise RecipeStepStop("DATA_INVALID")
    if code != 0. or normalize_output_on(output_is_on) is not False:
        raise RecipeStepStop("SAFETY_STOP")
    # Freshness window alone is insufficient: a frozen Native callback
    # remains younger than MAX_AGE_S and could authorise the next SET.
    # Also require an OFF witness produced AFTER the prior execution receipt.
    cursor=(item["connection_generation"],stamp)
    if (previous is not None and (not isinstance(previous,tuple)
            or len(previous)!=2 or previous[0]!=cursor[0]
            or stamp<=previous[1])):
        raise RecipeStepStop("DATA_INVALID")
    if after_monotonic is not None and stamp<=after_monotonic:
        raise RecipeStepStop("DATA_INVALID")
    return cursor
