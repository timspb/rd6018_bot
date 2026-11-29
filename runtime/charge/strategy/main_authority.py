"""Authoritative MAIN transition policy.

This module is the canonical owner of MAIN transition semantics. It is pure:
no controller mutation, persistence, UI or physical execution.
"""

from __future__ import annotations

from typing import Any, Optional

from runtime.charge.evidence.first_stage import FirstStageAssessment, FirstStageState
from recovery_policy import (
    RecoveryDecision,
    is_unsafe_recovery_decision as _unsafe_policy_decision,
)

from runtime.charge.decisions import AuthorityAction, AuthorityDecision
from runtime.charge.evidence.service_assessment import MixObjective


AUTOMATIC_HV_INTENTS = frozenset({"recovery", "conditioning"})
RECOVERY_INTENTS = AUTOMATIC_HV_INTENTS


def decide_main_transition(
    *,
    profile: str,
    intent: Any,
    first_stage: Optional[FirstStageAssessment],
    policy_decision: RecoveryDecision,
    seconds_since_current_min: Optional[float],
    required_tail_hold_s: float,
    agm_stage_idx: int = 0,
    agm_stage_count: int = 1,
    desulf_attempts: int = 0,
    max_desulf_attempts: int = 0,
    high_plateau_c_rate: Optional[float] = None,
    main_elapsed_s: Optional[float] = None,
    main_limit_s: Optional[float] = None,
    current_a: Optional[float] = None,
    is_cv: bool = False,
    adaptive_recovery_plateau: str | None = None,
    adaptive_recovery_enabled: bool = False,
    mix_objective: MixObjective | None = None,
) -> AuthorityDecision:
    """Choose the authoritative MAIN transition.

    NORMAL completes without automatic recovery. DIAGNOSTIC cannot create HV.
    D08: exhaustion or timeout requests existing OFF/review, not escalation.
    Other admitted stage routes retain their current behavior pending D08 migration.
    """
    _ = (high_plateau_c_rate, current_a, is_cv)

    if _unsafe_policy_decision(policy_decision):
        return AuthorityDecision(
            AuthorityAction.STOP_AND_DIAGNOSE,
            f"policy_{policy_decision.value}",
        )

    profile_upper = str(profile).strip().upper()
    intent_key = str(getattr(intent, "value", intent)).strip().lower()
    hv_allowed = intent_key in AUTOMATIC_HV_INTENTS

    if first_stage is not None and first_stage.state in {
        FirstStageState.TELEMETRY_INVALID,
        FirstStageState.THERMALLY_UNSTABLE,
        FirstStageState.VOLTAGE_UNSTABLE,
    }:
        return AuthorityDecision(
            AuthorityAction.STOP_AND_DIAGNOSE,
            f"main_{first_stage.state.value}",
        )

    if (
        main_elapsed_s is not None
        and main_limit_s is not None
        and float(main_elapsed_s) >= float(main_limit_s)
    ):
        if intent_key == "normal":
            return AuthorityDecision(AuthorityAction.STOP_AND_DIAGNOSE, "main_timeout_normal_review")
        if not hv_allowed:
            return AuthorityDecision(
                AuthorityAction.STOP_AND_DIAGNOSE,
                "main_timeout_diagnostic_no_hv",
            )
        return AuthorityDecision(
            AuthorityAction.STOP_AND_DIAGNOSE,
            "main_timeout_recovery_review",
        )

    if first_stage is None:
        return AuthorityDecision(AuthorityAction.CONTINUE, "main_evidence_not_ready")

    if (adaptive_recovery_enabled and profile_upper == "EFB"
            and intent_key in {"recovery", "conditioning"}):
        # One existing MAIN owner. The observer cannot authorize HV.
        # Existing recipe, budget, safety veto, temperature and actuation
        # boundaries remain mandatory.
        if adaptive_recovery_plateau == "confirmed":
            if desulf_attempts < max_desulf_attempts:
                return AuthorityDecision(
                    AuthorityAction.ENTER_DESULFATION,
                    "efb_adaptive_plateau_intermediate_recovery",
                )
            return AuthorityDecision(
                AuthorityAction.STOP_AND_DIAGNOSE,
                "recovery_budget_exhausted_review",
            )
        # In opt-in EFB Recovery, legacy 40m and 0.004C are not
        # transition gates. No new HV on invalid/inconclusive data.
        return AuthorityDecision(AuthorityAction.CONTINUE, "efb_adaptive_plateau_observing")

    if first_stage.state == FirstStageState.STUCK_PLATEAU:
        if intent_key == "normal":
            return AuthorityDecision(AuthorityAction.CONTINUE, "normal_plateau_wait_for_tail")
        if not hv_allowed:
            return AuthorityDecision(
                AuthorityAction.STOP_AND_DIAGNOSE,
                "persistent_main_plateau_diagnostic_no_hv",
            )
        if desulf_attempts < max_desulf_attempts:
            return AuthorityDecision(
                AuthorityAction.ENTER_DESULFATION,
                "moderate_stable_cv_plateau_recovery_evidence",
            )
        return AuthorityDecision(
            AuthorityAction.STOP_AND_DIAGNOSE,
            "recovery_budget_exhausted_review",
        )

    if first_stage.state == FirstStageState.TAIL_READY:
        age = float(seconds_since_current_min or 0.0)
        if age < float(required_tail_hold_s):
            return AuthorityDecision(
                AuthorityAction.CONTINUE,
                "tail_ready_but_hold_not_complete",
            )
        if profile_upper == "AGM" and int(agm_stage_idx) < int(agm_stage_count) - 1:
            return AuthorityDecision(
                AuthorityAction.ADVANCE_AGM_STEP,
                "agm_tail_hold_complete_advance_voltage_step",
            )
        if intent_key == "normal":
            return AuthorityDecision(AuthorityAction.COMPLETE_NORMAL, "main_tail_hold_complete_normal")
        if hv_allowed:
            # Existing AGM profile is deliberately not redefined by this
            # free-electrolyte objective. Its legacy route needs separate audit.
            if profile_upper == "AGM":
                return AuthorityDecision(
                    AuthorityAction.ENTER_MIX, "main_tail_hold_complete_recovery_mix",
                )
            if isinstance(mix_objective, MixObjective) and mix_objective.established_for(profile):
                return AuthorityDecision(
                    AuthorityAction.ENTER_MIX, "main_tail_hold_complete_independent_mix_objective",
                )
            return AuthorityDecision(
                AuthorityAction.STOP_AND_DIAGNOSE, "main_tail_mix_objective_unestablished",
            )
        return AuthorityDecision(
            AuthorityAction.COMPLETE_TO_SAFE_WAIT,
            "main_tail_hold_complete_diagnostic_no_hv",
        )

    return AuthorityDecision(AuthorityAction.CONTINUE, "main_bulk_or_taper_continues")


__all__ = [
    "AUTOMATIC_HV_INTENTS",
    "RECOVERY_INTENTS",
    "decide_main_transition",
]
