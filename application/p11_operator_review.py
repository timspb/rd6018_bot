"""D08/P11 operator-reviewed diagnostic OFF reason in the existing registry.

This is a *pre-exposure* review writer, never an actuation or an in-flight
mutation. Its single compare-and-insert shares the registry's version guard.
A new review makes any old running session binding stale; active sessions are
therefore rejected before attempting to supersede the review.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview


@dataclass(frozen=True)
class P11OperatorReviewResult:
    battery_id: str
    review_id: int
    diagnostic_reference: str


async def approve_p11_diagnostic_off(*, battery_id: str, independent_reference: str,
                                    reviewed_at: float, session_active: bool) -> P11OperatorReviewResult:
    """Append a reviewed P11 OFF reason, without authorizing START or Output OFF.

    Callers must establish that *no* session is active, not merely that the
    selected battery differs. This avoids changing the disposition behind an
    existing session's immutable review binding.
    """
    if session_active is not False:
        raise ValueError("p11_review_requires_inactive_charge_session")
    if (not isinstance(battery_id,str) or not battery_id.strip()
            or not isinstance(independent_reference,str)
            or not independent_reference.strip() or len(independent_reference)>500
            or "|" in independent_reference or "\n" in independent_reference
            or "\r" in independent_reference
            or type(reviewed_at) not in (int,float)
            or not math.isfinite(reviewed_at) or reviewed_at<=0):
        raise ValueError("p11_review_requires_explicit_independent_reference")
    from battery_registry import latest_service_review, record_service_review
    record = await latest_service_review(battery_id)
    if (record is None or record.current is not True
            or record.identity.battery_id != battery_id
            or record.intent not in {ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING}
            or not record.recipe_scope.startswith("native:")
            or record.evidence.assess(record.identity,record.intent)
               is not RecoveryReview.CANDIDATE_REVIEWED):
        raise ValueError("p11_review_requires_current_recovery_method")
    if reviewed_at <= record.reviewed_at:
        raise ValueError("p11_review_timestamp_must_advance")
    evidence = record.evidence
    if (evidence.desulfation_domain is None or evidence.reviewed_budget is None
            or evidence.reviewed_budget.mixed is not None
            or not evidence.method_reference.strip()
            or not evidence.reviewed_budget.desulfation_phase_ids):
        raise ValueError("p11_review_requires_complete_native_budget")
    if evidence.p11_diagnostic_off_reference == independent_reference:
        raise ValueError("p11_review_already_recorded")
    candidate = replace(evidence,p11_diagnostic_off_reference=independent_reference)
    # The existing registry's INSERT SELECT atomically checks the battery
    # preimage AND the exact latest review. Never edit or overwrite the row.
    review_id = await record_service_review(
        battery_id,intent=record.intent,recipe_scope=record.recipe_scope,
        evidence=candidate,reviewed_at=reviewed_at,
        expected_latest_review_id=record.review_id)
    return P11OperatorReviewResult(battery_id,review_id,independent_reference)


__all__=["P11OperatorReviewResult","approve_p11_diagnostic_off"]
