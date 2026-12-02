"""Opt-in recipe adapter to the existing ExecutionPort; no second hardware owner."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from application.execution_intent.models import ExecutionIntent, SafetyContext
from runtime.charge.programs.recipe_dispatch import ActionReceipt, PendingAction


@dataclass(frozen=True)
class RecipeExecutionIdentity:
    session_id: str
    trace_id: str


async def execute_recipe_action(*, port: Any, pending: PendingAction,
                                identity: RecipeExecutionIdentity,
                                safety_context: SafetyContext,
                                recipe_voltage_ceiling_v: float | None = None,
                                on_verified_off_observed=None,
                                strict_off_proof: bool = False) -> ActionReceipt:
    """Execute only within an externally admitted, already-active session.

    Setpoints never enable the output; OFF uses the existing verified OFF path.
    Startup and resume still belong exclusively to the production START owner.
    """
    if not identity.session_id or not identity.trace_id:
        raise ValueError("existing charge session identity required")
    if not isinstance(safety_context, SafetyContext):
        raise ValueError("existing execution safety context required")
    if pending.operation == "wait":
        return ActionReceipt(pending.action_id, True, True, False)
    if pending.operation not in {"set", "off"}:
        raise ValueError("unsupported recipe operation")
    if pending.operation == "set":
        if getattr(port, "guarded_restore_activated_off", False):
            return ActionReceipt(pending.action_id, False, False, False)
        v, i = pending.parameters["voltage_v"], pending.parameters["current_a"]
    else:
        v, i = 0.0, 0.0
    intent = ExecutionIntent(
        requested_voltage_v=v, requested_current_a=i,
        requested_mode="RECIPE_ACTIVE" if pending.operation == "set" else "RECIPE_OFF",
        source_decision_id=pending.action_id,
        safety_context=safety_context,
    )
    if pending.operation == "off":
        options={} if on_verified_off_observed is None else {
            "on_verified_off_observed":on_verified_off_observed}
        if strict_off_proof is True:
            options["strict_native_proof"] = True
        elif strict_off_proof is not False:
            raise ValueError("strict_off_proof_must_be_boolean")
        result = await port.disable(intent, identity=identity, reason="recipe_step_off",**options)
    else:
        # Reuse the existing ExecutionPort for OFF -> ON; the transport/Safety
        # owner is intentionally not exposed to this recipe adapter.
        live = await port.read_live()
        switch = str(live.get("switch", "")).lower()
        if switch not in {"on", "true", "1", "off", "false", "0"}:
            # ESP Native-only hardware has an authoritative fresh R18 mirror,
            # but may expose no legacy 'switch' string. Respect its source,
            # timestamp and connection generation instead of guessing OFF.
            from application.recipe_existing_session import verify_recipe_pause
            from runtime.charge.programs.recipe_engine import RecipeStepStop
            import time
            try:
                verify_recipe_pause(
                    live,False,now_monotonic=time.monotonic(),
                )
            except RecipeStepStop:
                return ActionReceipt(pending.action_id,False,False,False)
            switch="off"
        if switch in {"off", "false", "0"}:
            if recipe_voltage_ceiling_v is None:
                return ActionReceipt(pending.action_id, False, False, False)
            result = await port.enable(
                intent, identity=identity,
                recipe_voltage_ceiling_v=float(recipe_voltage_ceiling_v),
            )
        else:
            result = await port.apply_intent(intent, identity=identity)
    return ActionReceipt(
        action_id=pending.action_id,
        accepted=bool(result.accepted),
        verified=bool(result.verified),
        output_off=bool(result.verified) if pending.operation == "off" else False,
        native_off_witness_reference=(
            getattr(result,"native_off_witness_reference",None)
            if pending.operation=="off" and strict_off_proof is True
            and result.verified else None),
    )
