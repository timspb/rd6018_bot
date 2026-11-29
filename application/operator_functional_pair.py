"""D08 P4: operator appends a matched function pair to the existing review.

No new persistence table, writer, charge task or actuator. The current
operator assessment (notably independent danger and no-charge evidence)
survives unchanged; SPECIAL RECOVERY and reviewed-budget records cannot be
silently repinned to a new review ID. Old reviews are never revived.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from pb_domain import ChargeIntent
from runtime.charge.evidence.functional_comparison import (
    ReviewedFunctionalComparison, assess_functional_comparison,
)
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence,
)


@dataclass(frozen=True)
class OperatorPairReceipt:
    review_id: int
    battery_id: str
    effect: str
    function: str
    repeated: bool
    compared: bool


async def append_operator_functional_pair(*, pair: ReviewedFunctionalComparison,
                                          reviewed_at: float,
                                          registry: Any = None) -> OperatorPairReceipt:
    if registry is None:
        import battery_registry as registry
    evaluated = assess_functional_comparison(pair)
    if not evaluated.comparable:
        raise ValueError("functional_pair_not_comparable:" + evaluated.reason)

    battery_id = pair.before.battery_id
    record = await registry.get_battery(battery_id)
    if record is None or record.identity.battery_id != battery_id:
        raise KeyError("functional_pair_registered_battery_required")
    snapshot = getattr(record, "registry_snapshot", "")
    if not snapshot:
        raise ValueError("functional_pair_registry_revision_unavailable")
    existing = await registry.latest_service_review(battery_id)
    previous_id = existing.review_id if existing is not None else 0
    if existing is not None and existing.current:
        if existing.identity != record.identity:
            raise ValueError("functional_pair_battery_identity_changed")
        if (existing.intent is not ChargeIntent.NORMAL
                or existing.evidence.desulfation_domain is not None
                or existing.evidence.reviewed_budget is not None):
            raise ValueError("functional_pair_cannot_repin_special_recovery_review")
        if existing.evidence.functional_comparison == pair:
            return OperatorPairReceipt(
                existing.review_id, battery_id,
                evaluated.functional.effect.value,
                evaluated.functional.function.value,
                True, True,
            )
        # Updating the evidence pair never resets an independent danger,
        # service adequacy or charge need recorded by the operator.
        evidence = replace(existing.evidence, functional_comparison=pair)
        intent = existing.intent
        scope = existing.recipe_scope
    else:
        # A stale review cannot be revived, especially an old reviewed START
        # or danger claim. A new pair alone has no physical admission.
        evidence = ServiceReviewEvidence(
            function=FunctionalAssessment.UNKNOWN,
            history_kind="unknown", dangerous_defect=None,
            functional_comparison=pair,
        )
        intent = ChargeIntent.NORMAL
        scope = "default"
    review_id = await registry.record_service_review(
        battery_id, intent=intent, recipe_scope=scope,
        evidence=evidence, reviewed_at=reviewed_at,
        expected_latest_review_id=previous_id,
        expected_battery_snapshot=snapshot,
    )
    return OperatorPairReceipt(
        review_id, battery_id, evaluated.functional.effect.value,
        evaluated.functional.function.value, False, True,
    )
