"""Fail-closed pre-actuation check for actual Native RECOVERY session identity.

This is NOT a budget runner. The existing ExecutionPort retains exclusive
physical ownership. A numeric-domain review cannot become executable merely
because a session was restored, stale, or bypassed the START review.

For ordinary unreviewed Native programs the check has no new control policy.
For a real bound Native recovery session, an inaccessible/superseded review is
also unsafe to energize, because the binding is immutable.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    SessionServiceReview, RecoveryReview,
)
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection


@dataclass(frozen=True)
class NativeRuntimeDisposition:
    block: bool
    reason: str
    numeric_domain: bool = False


def _bound_native_recovery(controller: Any):
    review=getattr(controller, "_service_review_binding", None)
    native=getattr(controller, "_native_recipe_session_selection", None)
    if not isinstance(review,SessionServiceReview):
        return None
    # Review scope is not a trusted selector for *whether* to check safety.
    # A restored Native selection with a corrupted/non-native review scope
    # must fail identity matching, not masquerade as an ordinary session.
    # Real unbound step recipes remain outside this Native-specific guard.
    if isinstance(native,NativeRecipeSessionSelection):
        return review,native
    if not isinstance(review.scope,str) or not review.scope.startswith("native:"):
        return None
    # Missing/malformed native selection fails closed for bound Native scope.
    return review,native


async def inspect_native_runtime_disposition(controller: Any
                                             ) -> NativeRuntimeDisposition:
    bound=_bound_native_recovery(controller)
    if bound is None:
        return NativeRuntimeDisposition(False,"not_bound_native_recovery")
    review,native=bound
    if review.intent not in {ChargeIntent.RECOVERY.value,
                            ChargeIntent.CONDITIONING.value}:
        return NativeRuntimeDisposition(True,"native_runtime_intent_invalid")
    if not isinstance(native,NativeRecipeSessionSelection):
        return NativeRuntimeDisposition(True,"native_runtime_selection_invalid")
    actual_intent=getattr(controller,"_v2_intent",None)
    actual_intent=getattr(actual_intent,"value",actual_intent)
    if actual_intent is not None and actual_intent!=review.intent:
        return NativeRuntimeDisposition(True,"native_runtime_intent_mismatch")
    actual_profile=getattr(controller,"battery_type",None)
    if actual_profile is not None and actual_profile!=native.profile:
        return NativeRuntimeDisposition(True,"native_runtime_profile_mismatch")
    if (review.scope!=f"native:{native.name}:{native.version}"
            or review.session_id!=getattr(controller,"_v2_trace_session_id",None)
            or review.battery_id!=getattr(controller,"_v2_battery_id",None)
            or review.intent!=native.intent):
        return NativeRuntimeDisposition(True,"native_runtime_binding_mismatch")
    try:
        native=NativeRecipeSessionSelection.from_document(native.to_document())
        from battery_registry import latest_service_review
        stored=await latest_service_review(review.battery_id)
        if (stored is None or stored.current is not True
                or stored.review_id!=review.review_id
                or stored.recipe_scope!=review.scope
                or stored.identity.battery_id!=review.battery_id
                or stored.intent.value!=review.intent):
            return NativeRuntimeDisposition(True,"native_runtime_review_stale")
        if stored.evidence.assess(stored.identity,stored.intent) is not RecoveryReview.CANDIDATE_REVIEWED:
            return NativeRuntimeDisposition(True,"native_runtime_review_not_accepted")
        evidence=stored.evidence
        # Ordinary recovery (without the experimental numeric domain) is
        # governed by the unchanged established controller/Safety owners.
        if evidence.desulfation_domain is None:
            return NativeRuntimeDisposition(False,"ordinary_native_recovery")
        plan=evidence.reviewed_budget
        if plan is None:
            return NativeRuntimeDisposition(True,"native_numeric_domain_budget_missing",True)
        if plan.recipe_digest!=native.content_sha256 or plan.mixed is not None:
            return NativeRuntimeDisposition(True,"native_numeric_domain_recipe_mismatch",True)
        from runtime.charge.strategy.native_budget_coverage import assess_native_budget_coverage
        coverage=assess_native_budget_coverage(plan)
        # The existing physical owner and durable ledger have no production
        # Native clock/containment witness. Coverage is ALWAYS nonexecutable.
        if coverage.executable:
            # Even a complete source-only plan is not a physical execution
            # reservation; no positive admission route exists in this module.
            return NativeRuntimeDisposition(True,"native_numeric_domain_owner_unbound",True)
        return NativeRuntimeDisposition(True,"native_numeric_domain_budget_not_executable",True)
    except Exception:
        # A newly unavailable registry must never green-light an already
        # bound recovery session's unverified next physical command.
        return NativeRuntimeDisposition(True,"native_runtime_review_unavailable")


def requires_native_runtime_check(actions: Mapping[str,Any],live: Mapping[str,Any]) -> bool:
    """Check before energization, setpoint writes, or continued observed ON."""
    if any(key in actions for key in (
        "turn_on", "set_voltage", "set_current",
        "verified_enable_transition", "desulf_verified_current_reduction",
    )):
        return True
    code=live.get("output_state_code_v2") if isinstance(live,Mapping) else None
    # Native/HA transport may represent R18 as int, float or decimal text.
    # A missing/invalid output state is UNKNOWN, not permission to skip an
    # active native-budget review. Existing ordinary sessions keep their own
    # unchanged safety decisions after the review is validated.
    if type(code) in (int,float,str):
        if isinstance(code,str) and code.strip().lower()=="off":
            return False
        if isinstance(code,str) and code.strip().lower()=="on":
            return True
        try:
            return float(code)!=0.0
        except (ValueError,TypeError,OverflowError):
            return True
    return True


async def enforce_native_runtime_interlock(*, controller: Any, actions: Mapping[str,Any],
                                           live: Mapping[str,Any], execution_port: Any) -> None:
    """Contain under the *existing* port; never accept an OFF ACK as proof.

    STOP/physical OFF commands are always allowed through the ordinary port.
    P11 terminal OFF already has its own post-command R18 proof path.
    """
    # A pure protective OFF is never conditional on registry availability,
    # output state, or an experimental plan. Do not mask an ON/setpoint action
    # smuggled into the same batch: only strictly OFF-only batches bypass.
    could_energize = any(key in actions for key in (
        "turn_on", "set_voltage", "set_current",
        "verified_enable_transition", "desulf_verified_current_reduction",
    ))
    if (not _bound_native_recovery(controller)
            or (actions.get("p11_diagnostic_pause") is not None
                and actions.get("turn_off") is True
                and not could_energize)
            or (actions.get("turn_off") is True and not could_energize)
            or (actions.get("emergency_stop") is True and not could_energize)
            or not requires_native_runtime_check(actions,live)):
        return
    disposition=await inspect_native_runtime_disposition(controller)
    if not disposition.block:
        return
    evidence=None
    try:
        evidence=await execution_port.request_verified_off_evidence()
    finally:
        # Even independently proven OFF does NOT authorize this recovered
        # session to continue. Only later explicit operator clearance may
        # release the existing sticky recovery guard.
        execution_port.session_recovery_guard.quarantine(
            "native_budget_interlock:"+disposition.reason)
    from application.operator_recovery_clearance import VerifiedOffEvidence
    if not isinstance(evidence,VerifiedOffEvidence):
        raise RuntimeError("Native reviewed recovery blocked; physical OFF unconfirmed")
    raise RuntimeError("Native reviewed recovery blocked; physical OFF verified")


__all__=["NativeRuntimeDisposition","inspect_native_runtime_disposition",
         "requires_native_runtime_check","enforce_native_runtime_interlock"]
