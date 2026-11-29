"""D08 recovery admission at the existing START boundary, not an executor."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import logging

from application.recipe_policy import chemistry_for_profile
from pb_domain import BatteryIdentity, BatteryCondition, ChargeIntent, ChargeContext
from recipe_engine import select_recipe_envelope
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.evidence.service_assessment import RecoveryReview

logger = logging.getLogger("rd6018")


@dataclass(frozen=True)
class StartServiceReview:
    status: RecoveryReview
    review_id: int | None = None
    battery_identity: BatteryIdentity | None = None
    detail: str = ""
    desulfation_domain: DesulfationResearchDomain | None = None

    @property
    def allowed(self) -> bool:
        return self.status in {RecoveryReview.NOT_REQUESTED, RecoveryReview.CANDIDATE_REVIEWED}

    @property
    def reason(self) -> str:
        return "service_review:" + self.status.value + (":" + self.detail if self.detail else "")


def recipe_scope(*, recipe_id=None, recipe_version=None, native_name=None, native_version=None) -> str:
    if recipe_id is not None:
        return f"step:{recipe_id}:{recipe_version}"
    if native_name is not None:
        return f"native:{native_name}:{native_version}"
    return "default"


async def review_automatic_start(*, profile: str, capacity_ah: float, battery_id: str,
                                 intent: ChargeIntent, condition: BatteryCondition,
                                 scope: str) -> StartServiceReview:
    # NORMAL/DIAGNOSTIC do not require recovery evidence or query this store.
    if intent not in {ChargeIntent.RECOVERY, ChargeIntent.CONDITIONING}:
        return StartServiceReview(RecoveryReview.NOT_REQUESTED)
    from battery_registry import latest_service_review
    try:
        record = await latest_service_review(battery_id)
        if record is None:
            return StartServiceReview(RecoveryReview.REVIEW_REQUIRED, detail="no_review")
        if record.evidence.dangerous_defect is True:
            return StartServiceReview(RecoveryReview.SAFETY_STOP, record.review_id, detail="dangerous_defect")
        if (not record.current or record.identity.chemistry is not chemistry_for_profile(profile)
                or abs(record.identity.nominal_capacity_ah - float(capacity_ah)) > 1e-9
                or record.condition is not condition or record.intent is not intent
                or record.recipe_scope != scope):
            return StartServiceReview(RecoveryReview.REVIEW_REQUIRED, record.review_id, detail="review_context_changed")
        status = record.evidence.assess(record.identity, intent)
        domain = record.evidence.desulfation_domain
        if status is RecoveryReview.CANDIDATE_REVIEWED and domain is not None:
            # Numeric experimental domains do not extend the generic/hardware
            # target envelope. They are phase bounds, not ordinary MAIN limits.
            envelope = select_recipe_envelope(ChargeContext(
                identity=record.identity, intent=intent, condition=record.condition))
            if (domain.max_voltage_v > envelope.voltage_ceiling_v
                    or domain.max_current_a > envelope.hv_current_limit_a):
                return StartServiceReview(
                    RecoveryReview.REVIEW_REQUIRED, record.review_id, record.identity,
                    "numeric_domain_outside_existing_envelope", domain)
            # Existing sampled exposure is explicitly not budget_eligible.
            # Never silently execute a numeric-domain experiment as legacy
            # fixed DESULF or discard its declared limits.
            return StartServiceReview(
                RecoveryReview.REVIEW_REQUIRED, record.review_id, record.identity,
                "numeric_domain_budget_not_executable", domain)
        return StartServiceReview(status, record.review_id, record.identity,
                                  desulfation_domain=domain)
    except Exception:
        logger.exception("D08 service review unavailable")
        return StartServiceReview(RecoveryReview.REVIEW_REQUIRED, detail="review_unavailable")
