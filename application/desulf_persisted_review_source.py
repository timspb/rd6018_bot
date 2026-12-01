"""Read live D08 review + the EXISTING Native budget journal without actuation.

A durable review is NOT a licence to execute numerical RECOVERY. Missing or
pending physical proof remains HOLD. No new store, task, clock or dispatcher.
"""
from __future__ import annotations

from typing import Any

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import RecoveryReview, SessionServiceReview
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity


def _result(reason: str, *, review_id: int | None = None,
            revision: int | None = None, pending: bool = False,
            p11_reference: str = "", assessed: bool = False,
            reviewed_ids: tuple[str, ...] = (),
            spent_ids: tuple[str, ...] = (),
            functional_outcome: dict | None = None,
            inventory: object | None = None) -> dict:
    return {
        "source": "CURRENT_REVIEW_AND_BUDGET_SQLITE",
        "status": "REVIEWED_ONLY" if assessed else "HOLD",
        "reason": reason,
        "review_id": review_id,
        "budget_revision": revision,
        "pending_exposure": pending,
        "p11_diagnostic_reviewed": bool(p11_reference),
        "reviewed_alternative_ids": list(reviewed_ids),
        "spent_alternative_ids": list(spent_ids),
        "unspent_alternative_ids": [x for x in reviewed_ids if x not in spent_ids],
        "independent_rest_comparable": False,
        "completed_treatment_functional_outcome": functional_outcome,
        "disposition": "REASSESS_OFF" if pending or (
            inventory is not None and inventory.spent_ids) else "OBSERVE",
        "may_actuate": False,
        "live_input_qualified": False,
        "next_numeric_exposure_authorized": False,
        "desulf_attempt_inventory": (
            {"status":inventory.status,
             "reason":inventory.reason,
             "verified_off_alternative_ids":list(inventory.verified_off_ids),
             "pending_operation_ids":list(inventory.pending_ids),
             "independent_rest_comparable":False,
             "next_numeric_exposure_authorized":False}
            if inventory is not None else None),
    }


async def inspect_current_desulf_review(host: Any) -> dict | None:
    """Return read-only validated review / journal position for the current tick."""
    binding = getattr(host, "_service_review_binding", None)
    selected = getattr(host, "_native_recipe_session_selection", None)
    if not isinstance(binding, SessionServiceReview) or not isinstance(
            selected, NativeRecipeSessionSelection):
        return None
    if (binding.scope != f"native:{selected.name}:{selected.version}"
            or binding.intent not in {ChargeIntent.RECOVERY.value,
                                      ChargeIntent.CONDITIONING.value}
            or binding.intent != selected.intent
            or binding.session_id != getattr(host, "_v2_trace_session_id", None)
            or binding.battery_id != getattr(host, "_v2_battery_id", None)
            or selected.profile != getattr(host, "battery_type", None)):
        return _result("native_recovery_binding_mismatch")
    try:
        # Validates exact pinned content, not merely the cached hash.
        selected = NativeRecipeSessionSelection.from_document(selected.to_document())
        from battery_registry import latest_service_review
        record = await latest_service_review(binding.battery_id)
        if (record is None or record.current is not True
                or record.review_id != binding.review_id
                or record.recipe_scope != binding.scope
                or record.intent.value != binding.intent
                or record.identity.battery_id != binding.battery_id
                or record.evidence.assess(record.identity, record.intent)
                    is not RecoveryReview.CANDIDATE_REVIEWED):
            return _result("service_review_not_current")
        evidence = record.evidence
        if evidence.desulfation_domain is None or evidence.reviewed_budget is None:
            return _result("reviewed_numeric_domain_or_budget_missing",
                           review_id=binding.review_id)
        identity = BudgetIdentity(binding.session_id, binding.battery_id,
                                  binding.review_id, binding.scope,
                                  selected.content_sha256)
        from application.recovery_budget_store import read_budget
        revision, ledger = await read_budget(identity)
        if (ledger.reviewed is not True or ledger.plan.identity != identity
                or ledger.plan != evidence.reviewed_budget.bind(identity)
                or ledger.plan.mixed is not None
                or ledger.invalid_reason is not None
                or ledger.halt is not None or ledger.retirement is not None):
            return _result("reviewed_budget_unavailable_or_terminal",
                           review_id=binding.review_id, revision=revision)
        from runtime.charge.strategy.native_budget_coverage import assess_native_budget_coverage
        coverage = assess_native_budget_coverage(evidence.reviewed_budget)
        if (coverage.missing_phase_ids or coverage.unexpected_phase_ids
                or coverage.incorrect_desulf_ids):
            return _result("reviewed_native_phase_inventory_mismatch",
                           review_id=binding.review_id, revision=revision)
        from runtime.charge.evidence.desulf_attempt_inventory import (
            reconcile_desulf_attempts,
        )
        inventory=reconcile_desulf_attempts(
            ledger,evidence.reviewed_budget,
            evidence.reviewed_desulf_alternatives,
            method_reference=evidence.method_reference,
            domain=evidence.desulfation_domain,
            p11_reference=evidence.p11_diagnostic_off_reference,
        )
        if inventory.status == "HOLD":
            return _result(
                "desulf_inventory_" + inventory.reason,
                review_id=binding.review_id,revision=revision,
                pending=bool(inventory.pending_ids),
                reviewed_ids=inventory.reviewed_ids,
                spent_ids=inventory.spent_ids,
                inventory=inventory)
        reviewed_ids=inventory.reviewed_ids
        spent_ids=inventory.spent_ids
        from runtime.charge.evidence.desulf_persisted_functional_outcome import (
            project_reviewed_desulf_outcome,
        )
        outcome=project_reviewed_desulf_outcome(
            evidence,battery_id=binding.battery_id)
        return _result(
            "native_budget_exposure_pending_no_new_reservation"
            if ledger.pending is not None else
            "review_and_budget_current_physical_cutoff_unqualified",
            review_id=binding.review_id,
            revision=revision, pending=ledger.pending is not None,
            p11_reference=evidence.p11_diagnostic_off_reference,
            assessed=True, reviewed_ids=reviewed_ids, spent_ids=spent_ids,
            functional_outcome=outcome,inventory=inventory)
    except Exception:
        # A missing SQLite table/registry or changed native recipe cannot
        # elevate review evidence into a positive execution proposal.
        return _result("review_or_budget_source_unavailable")


__all__ = ["inspect_current_desulf_review"]
