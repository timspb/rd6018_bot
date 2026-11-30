"""Bind optional P11 diagnostic OFF to the *actual* append-only review/ledger.

This source gate performs no physical action, START, UI dispatch or clock
inference. It is called only for an explicitly supplied pending P11 request.
A raw host attribute is not a reviewed operation. Missing durable evidence
leaves the normal independent safety and stage-deadline logic untouched.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from runtime.charge.strategy.p11_diagnostic_pause import P11DiagnosticPauseRequest
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity
from runtime.charge.evidence.service_assessment import SessionServiceReview, RecoveryReview
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection


@dataclass(frozen=True)
class P11ReviewPermit:
    request: P11DiagnosticPauseRequest
    review_id: int
    budget_revision: int


async def bind_p11_current_review(request, *, binding, selected_native):
    """Return a tick-local permit after independent registry and journal reads.

    This is still an OFF-only research operation: no new charge exposure can
    be admitted from the permit, and a pending reservation is never refunded.
    """
    if (not isinstance(request, P11DiagnosticPauseRequest)
            or not isinstance(binding, SessionServiceReview)
            or not isinstance(selected_native, NativeRecipeSessionSelection)
            or binding.scope != f"native:{selected_native.name}:{selected_native.version}"
            or selected_native.intent != binding.intent
            or (request.session_id, request.battery_id, request.review_id,
                request.recipe_scope) != (binding.session_id, binding.battery_id,
                                         binding.review_id, binding.scope)):
        return None
    try:
        # The exact pinned recipe digest belongs to the reviewed budget.
        selected = NativeRecipeSessionSelection.from_document(
            selected_native.to_document())
        from battery_registry import latest_service_review
        record = await latest_service_review(binding.battery_id)
        if (record is None or record.current is not True
                or record.review_id != binding.review_id
                or record.recipe_scope != binding.scope
                or record.intent.value != binding.intent
                or record.evidence.assess(record.identity, record.intent)
                    is not RecoveryReview.CANDIDATE_REVIEWED):
            return None
        evidence = record.evidence
        reference = evidence.p11_diagnostic_off_reference
        domain = evidence.desulfation_domain
        plan = evidence.reviewed_budget
        if (not isinstance(reference, str) or not reference.strip()
                or domain is None or domain != request.domain
                or plan is None or plan.recipe_digest != selected.content_sha256
                or plan.mixed is not None
                or request.context.independent_reason != reference):
            return None
        alternatives = request.context.alternatives
        if (len(alternatives) != 1 or alternatives[0].target is not None
                or alternatives[0].evidence_reference != reference
                or alternatives[0].alternative_id != request.context.selected_alternative_id):
            return None
        identity = BudgetIdentity(binding.session_id, binding.battery_id,
                                  binding.review_id, binding.scope,
                                  selected.content_sha256)
        from application.recovery_budget_store import read_budget
        revision, ledger = await read_budget(identity)
        if (type(revision) is not int or revision < 1
                or ledger.reviewed is not True or ledger.pending is None
                or ledger.invalid_reason is not None or ledger.halt is not None
                or ledger.retirement is not None or ledger.plan != plan.bind(identity)
                or ledger.plan.identity != identity
                or ledger.pending.phase_id not in plan.desulfation_phase_ids):
            return None
        # All reserved (including presently active) time remains charged.
        # A caller's synthetic budget may not understate the durable ledger.
        pair = request.context.budgets
        phase = next(p for p in plan.phases if p.phase_id == ledger.pending.phase_id)
        if (pair.phase.domain != phase.limits.domain
                or pair.program.domain != plan.program.domain
                or pair.phase.max_wall_s != phase.limits.max_wall_s
                or pair.program.max_wall_s != plan.program.max_wall_s
                or pair.phase.max_attempts != phase.limits.max_attempts
                or pair.program.max_attempts != plan.program.max_attempts):
            return None
        reserved_program = ledger.reserved_program_s
        reserved_phase = math.fsum(e.reservation.through_off_upper_s
                                   for e in ledger.entries
                                   if e.reservation.phase_id == phase.phase_id)
        if (reserved_program is None
                or pair.program.exposure.potential_on_upper_s < reserved_program
                or pair.phase.exposure.potential_on_upper_s < reserved_phase
                or pair.program.reserved_attempts < len(ledger.entries)
                or pair.phase.reserved_attempts < sum(
                    e.reservation.phase_id == phase.phase_id for e in ledger.entries)):
            return None
        return P11ReviewPermit(request, record.review_id, revision)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


__all__ = ["P11ReviewPermit", "bind_p11_current_review"]
