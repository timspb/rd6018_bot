"""One existing runtime AUTO recipe STOP -> physical OFF -> durable STOP/HALT.

Does not create an output owner or call START. The source-durable STOP fence is
written only AFTER requesting containment; it does not claim successful OFF.
A positive terminal event requires a new Native post-command R18 proof.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import request_durable_recipe_stop
from runtime.charge.programs.recipe_runner_store import load_runner
from application.operator_recovery_clearance import VerifiedOffEvidence


async def stop_existing_recipe(*, actions: Mapping[str,Any],
                               controller: Any, execution_port: Any) -> str | None:
    name=actions.get("log_event")
    if not (isinstance(name,str) and name.startswith("RECIPE_STOP |")):
        return None
    if actions.get("turn_off") is not True or any(
        field in actions for field in (
            "turn_on","set_voltage","set_current","verified_enable_transition",
            "desulf_verified_current_reduction","p11_diagnostic_pause",
            "normal_completion_off_proof_required",
        )
    ):
        try:
            await execution_port.request_emergency_off()
        finally:
            execution_port.session_recovery_guard.quarantine(
                "recipe_stop_mixed_actions")
        raise RuntimeError("RECIPE_STOP cannot mix with energy actions")
    binding=getattr(controller,"_existing_recipe_execution_binding",None)
    if not isinstance(binding,ExistingRecipeBinding):
        # No trusted step binding. Containment must still precede any failure.
        try:
            await execution_port.request_emergency_off()
        finally:
            execution_port.session_recovery_guard.quarantine(
                "recipe_stop_owner_binding_unavailable")
        raise RuntimeError("RECIPE_STOP binding unavailable")

    physical=None
    try:
        physical=await execution_port.request_verified_off_evidence()
    except Exception:
        # Even if the physical owner itself fails, do not roll back an
        # already-observed unsafe recipe STOP.
        physical=None

    journal_error=None
    try:
        if binding.journal_path is None:
            raise RuntimeError("recipe_stop_journal_missing")
        saved=load_runner(binding.state_path,binding.session.recipe)
        # The prior tick may have durably written a pending command and then
        # raised, leaving the in-memory session one revision behind. The
        # checked, exact recipe digest of this saved state is authoritative.
        current=replace(binding.session,state=saved)
        await request_durable_recipe_stop(
            current,reason=name,state_path=binding.state_path,
            journal_path=binding.journal_path,
            reviewed_budget=binding.reviewed_budget)
        binding.session=current
    except Exception as exc:
        journal_error=type(exc).__name__

    if not isinstance(physical,VerifiedOffEvidence) or journal_error is not None:
        execution_port.session_recovery_guard.quarantine(
            "recipe_auto_stop_off_or_durable_fence_unconfirmed")
        raise RuntimeError(
            "RECIPE_STOP remains quarantined: "
            + ("no_new_native_off_proof" if not isinstance(
                physical,VerifiedOffEvidence) else "journal_"+journal_error)
        )
    return physical.transaction_id


__all__=["stop_existing_recipe"]
