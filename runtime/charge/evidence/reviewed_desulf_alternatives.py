"""Validate research-reviewed P09/P11 alternatives before registry storage.

These reviewed candidates are scientific evidence, NOT executable setpoints.
Their order is operator-reviewed, not generated from U/I trends.
"""
from __future__ import annotations

import math
from runtime.charge.strategy.desulfation import DesulfationTarget
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan


def validate_reviewed_desulf_alternatives(
    alternatives: tuple[ReviewedAlternative, ...], *,
    method_reference: str, domain, plan: ReviewedBudgetPlan | None,
    p11_reference: str,
) -> None:
    if type(alternatives) is not tuple:
        raise ValueError("reviewed_desulf_alternatives_must_be_tuple")
    if not alternatives:
        return
    if (not isinstance(method_reference,str) or not method_reference.strip()
            or plan is None or domain is None or plan.mixed is not None):
        raise ValueError("reviewed_desulf_alternatives_require_method_domain_budget")
    ids=set()
    for alternative in alternatives:
        if (not isinstance(alternative,ReviewedAlternative)
                or not isinstance(alternative.alternative_id,str)
                or not alternative.alternative_id.strip()
                or alternative.alternative_id != alternative.alternative_id.strip()
                or len(alternative.alternative_id)>100
                or not isinstance(alternative.evidence_reference,str)
                or not alternative.evidence_reference.strip()
                or alternative.alternative_id in ids):
            raise ValueError("reviewed_desulf_alternative_identity_invalid")
        ids.add(alternative.alternative_id)
        target=alternative.target
        if target is None:
            if (not p11_reference.strip()
                    or alternative.evidence_reference != p11_reference):
                raise ValueError("reviewed_diagnostic_rest_requires_p11_evidence")
            continue
        if not isinstance(target,DesulfationTarget):
            raise ValueError("reviewed_desulf_target_typed_required")
        v,i=target.voltage_v,target.current_a
        if any(type(n) not in (int,float) or not math.isfinite(n) or n<=0
               for n in (v,i)):
            raise ValueError("reviewed_desulf_target_invalid")
        phases=[p.limits.domain for p in plan.phases
                if p.phase_id in plan.desulfation_phase_ids]
        if (not phases or any(v>d.max_voltage_v or i>d.max_current_a
                              for d in (*phases,plan.program.domain,domain))):
            raise ValueError("reviewed_desulf_target_outside_domain")


def alternatives_from_document(raw) -> tuple[ReviewedAlternative, ...]:
    """Strict deserialize; preserve older reviews without this optional field."""
    if not isinstance(raw,list):
        raise ValueError("reviewed_desulf_alternatives_document_invalid")
    result=[]
    for entry in raw:
        if not isinstance(entry,dict) or set(entry)!={
                "alternative_id","evidence_reference","target"}:
            raise ValueError("reviewed_desulf_alternative_document_invalid")
        target=entry["target"]
        if target is not None:
            if not isinstance(target,dict) or set(target)!={"voltage_v","current_a"}:
                raise ValueError("reviewed_desulf_target_document_invalid")
            target=DesulfationTarget(**target)
        result.append(ReviewedAlternative(entry["alternative_id"],target,
                                          entry["evidence_reference"]))
    return tuple(result)


__all__=["validate_reviewed_desulf_alternatives","alternatives_from_document"]
