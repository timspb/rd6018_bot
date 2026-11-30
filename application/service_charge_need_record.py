"""D18 practical charge-need annotation in the existing battery service registry.

A brief operator assertion is evidence *of the statement*, not measured SOC,
capacity, charge acceptance or a dangerous-defect clearance. This service
updates only charge-need in the canonical reviewed record. It never owns
battery identity, hardware, a session, a timer, a table or another writer.

D18/S04: a separate functional capacity/CCA test is NOT a prerequisite for
ordinary charging when a current independent reason to charge exists.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite
from typing import Any

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence,
)


@dataclass(frozen=True)
class ChargeNeedReceipt:
    battery_id: str
    review_id: int
    need: bool | None
    repeated: bool
    reference: str


async def update_charge_need(
    *, battery_id: str, need: bool | None, source_reference: str,
    reviewed_at: float, registry: Any = None,
) -> ChargeNeedReceipt:
    """Record one independently attributed operator assertion.

    Preserve current independent danger, function, matched functional pair,
    and history facts; never repin specialized RECOVERY/budget reviews.
    An old/stale review contributes no current safety/functional evidence.
    Exact battery snapshot and latest review must still match at INSERT.
    """
    if not isinstance(battery_id, str) or not battery_id.strip():
        raise ValueError("registered_battery_id_required")
    if need is not None and type(need) is not bool:
        raise ValueError("charge_need_must_be_yes_no_unknown")
    if (need is not None and
            (not isinstance(source_reference, str)
             or not source_reference.startswith("operator_message:")
             or not source_reference[len("operator_message:"):].strip())):
        raise ValueError("operator_statement_reference_required")
    if type(reviewed_at) not in (float, int) or not isfinite(reviewed_at) or reviewed_at <= 0:
        raise ValueError("invalid_reviewed_at")
    if registry is None:
        import battery_registry as registry

    stored = await registry.get_battery(battery_id)
    if stored is None or stored.identity.battery_id != battery_id:
        raise KeyError("battery_not_registered")
    snapshot = getattr(stored, "registry_snapshot", "")
    if not isinstance(snapshot, str) or not snapshot:
        raise ValueError("battery_registry_snapshot_unavailable")
    prior = await registry.latest_service_review(battery_id)
    prior_id = prior.review_id if prior is not None else 0
    if prior is not None and prior.current:
        if prior.identity != stored.identity:
            raise ValueError("battery_identity_changed")
        if (prior.intent is not ChargeIntent.NORMAL
                or prior.evidence.desulfation_domain is not None
                or prior.evidence.reviewed_budget is not None):
            raise ValueError("current_recovery_review_cannot_be_replaced")
        if prior.evidence.ordinary_charge_needed is need:
            return ChargeNeedReceipt(
                battery_id, prior.review_id, need, True,
                prior.evidence.charge_need_reference,
            )
        # A change of asserted charge need NEVER erases a dangerous defect
        # or independently reviewed function. This also retains their refs.
        evidence = replace(
            prior.evidence,
            ordinary_charge_needed=need,
            charge_need_reference=source_reference if need is not None else "",
        )
        scope = prior.recipe_scope
    else:
        evidence = ServiceReviewEvidence(
            function=FunctionalAssessment.UNKNOWN,
            history_kind="unknown",
            dangerous_defect=None,
            ordinary_charge_needed=need,
            charge_need_reference=source_reference if need is not None else "",
        )
        scope = "default"
    review_id = await registry.record_service_review(
        battery_id, intent=ChargeIntent.NORMAL,
        recipe_scope=scope, evidence=evidence, reviewed_at=reviewed_at,
        expected_latest_review_id=prior_id,
        expected_battery_snapshot=snapshot,
    )
    return ChargeNeedReceipt(
        battery_id, review_id, need, False,
        source_reference if need is not None else "",
    )
