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
                                 scope: str,
                                 budgeted_research: bool = False) -> StartServiceReview:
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
            # A D34 non-energizing research START may bind the ORIGINAL
            # Step-budget executor. This remains a registry review, NOT a
            # physical ON grant: all original phase RESERVE/SET/SETTLE/RETIRE
            # and independent through-OFF bounds are still mandatory.
            # Standalone charge START continues to refuse numeric domains.
            if (budgeted_research is True
                    and scope.startswith("step:")
                    and record.evidence.reviewed_budget is not None):
                return StartServiceReview(
                    status,record.review_id,record.identity,
                    desulfation_domain=domain)
            return StartServiceReview(
                RecoveryReview.REVIEW_REQUIRED, record.review_id, record.identity,
                "numeric_domain_budget_not_executable", domain)
        return StartServiceReview(status, record.review_id, record.identity,
                                  desulfation_domain=domain)
    except Exception:
        logger.exception("D08 service review unavailable")
        return StartServiceReview(RecoveryReview.REVIEW_REQUIRED, detail="review_unavailable")


async def revalidate_bound_service_review(host: Any) -> str | None:
    """Recheck exact START review before resuming a bound session.

    Legacy sessions without a binding retain their previous contract.
    A newer approval is not a substitute for the original assessment.
    """
    from runtime.charge.evidence.service_assessment import SessionServiceReview
    binding = getattr(host, "_service_review_binding", None)
    if binding is None:
        return None
    try:
        # Composite method-local RECOVERY reviews belong to their immutable
        # D18 stage, not to the outer NORMAL service START intent. Re-read
        # the same original registry row under that method's scope.
        methods=getattr(host,"_research_method_reviews",None)
        if methods is not None:
            current=host._research_sequence_cursor
            stage=(current.plan.steps[current.position].reference
                   if current.position<len(current.plan.steps) else None)
            original=next((m for m in methods if m.stage_id==stage),None)
            if original is None:
                import json
                frozen=json.loads(current.plan.research_document_json)
                from application.research_mix_existing_owner import (
                    reviewed_mix_pair,
                )
                pair=reviewed_mix_pair(frozen)
                if pair is not None and pair[1]["id"]==stage:
                    original=next((m for m in methods
                                   if m.stage_id==pair[0]["id"]),None)
            if (original is not None
                    and original.intent in ("recovery","conditioning")):
                from application.research_method_reviews import (
                    recheck_original_method_binding,
                )
                import json
                frozen=json.loads(current.plan.research_document_json)
                if (binding.review_id!=original.review_id
                        or binding.scope!=original.scope
                        or binding.intent!=original.intent
                        or binding.session_id!=host._v2_trace_session_id
                        or await recheck_original_method_binding(original,frozen)
                            is None):
                    return "service_review:REVIEW_REQUIRED:original_method_changed"
                return None
        if not isinstance(binding, SessionServiceReview):
            return "service_review:REVIEW_REQUIRED:invalid_session_binding"
        native = getattr(host, "_native_recipe_session_selection", None)
        step = getattr(host, "_step_recipe_session_identity", None)
        if native is not None and step is not None:
            return "service_review:REVIEW_REQUIRED:ambiguous_session_recipe"
        scope = step.scope if step is not None else recipe_scope(
            native_name=native.name if native is not None else None,
            native_version=native.version if native is not None else None)
        if native is not None and binding.scope=="default":
            from application.research_mix_existing_owner import (
                scoped_research_mix_objective,
            )
            if scoped_research_mix_objective(host,binding,native):
                scope="default"
        elif native is not None and binding.scope.startswith("step:"):
            # A RECOVERY Native/MIX following an original DESULF budget is
            # never automatically admitted by the old Step scope. Only the
            # exact positively retired original D18 DESULF visit can bridge
            # this same immutable independent review to the pinned MIX.
            from application.research_combined_recovery import combined_scope_runtime
            if not combined_scope_runtime(host,binding,native):
                return "service_review:REVIEW_REQUIRED:combined_recovery_step_not_retired"
        from application.research_desulf_existing_owner import (
            scoped_research_desulf_review,
        )
        budgeted_research=scoped_research_desulf_review(host,binding)
        if budgeted_research:
            scope=binding.scope
        if (binding.session_id != host._v2_trace_session_id
                or binding.battery_id != host._v2_battery_id
                or binding.intent != host._v2_intent.value or binding.scope != scope):
            return "service_review:REVIEW_REQUIRED:session_context_changed"
        result = await review_automatic_start(
            profile=host.battery_type, capacity_ah=host.ah_capacity,
            battery_id=binding.battery_id, intent=host._v2_intent,
            condition=host._v2_condition_before, scope=scope,
            budgeted_research=budgeted_research)
        if not result.allowed:
            return result.reason
        if result.review_id != binding.review_id:
            return "service_review:REVIEW_REQUIRED:session_review_superseded"
        return None
    except Exception:
        logger.exception("Bound service review revalidation failed")
        return "service_review:REVIEW_REQUIRED:review_unavailable"


async def contain_invalid_restored_review(port: Any, reason: str) -> bool:
    """Latch existing recovery guard, then request OFF through existing owner."""
    try:
        port.session_recovery_guard.quarantine(reason)
    except Exception:
        # The guard latches RAM before persistence. Still attempt containment.
        logger.exception("Recovery containment persistence failed")
    try:
        return await port.request_verified_off() is True
    except Exception:
        logger.exception("Restored review OFF not confirmed")
        return False
