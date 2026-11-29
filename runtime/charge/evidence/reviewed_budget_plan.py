"""Immutable documented recovery plan, independent of session/actuation.

Stored with the existing battery review. Every executable step has its
own scope; the whole program has a separate scope. These are reviewed
limits, not measurements or proof of enforceable containment.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict, is_dataclass
from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    ScopeLimits, PhaseLimits, BudgetIdentity, BudgetPlan, validate_plan_limits,
)


@dataclass(frozen=True)
class ReviewedBudgetPlan:
    recipe_digest: str
    program: ScopeLimits
    phases: tuple[PhaseLimits,...]
    desulfation_phase_ids: tuple[str,...]
    review_reference: str
    # D29 source-only mixed review, NOT a production load admission.
    mixed: object | None = None

    def __post_init__(self):
        if (not isinstance(self.recipe_digest,str) or len(self.recipe_digest)!=64
                or any(c not in "0123456789abcdef" for c in self.recipe_digest)
                or not isinstance(self.review_reference,str) or not self.review_reference.strip()):
            raise ValueError("complete plan requires exact recipe digest and review reference")
        validate_plan_limits(self.program,self.phases)
        if self.mixed is not None:
            from runtime.discharge.mixed_plan import MixedPlan,decode_mixed
            if not isinstance(self.mixed,MixedPlan):
                if not is_dataclass(self.mixed) or isinstance(self.mixed,type):
                    raise ValueError("typed mixed review required")
                try:
                    object.__setattr__(self,"mixed",decode_mixed(asdict(self.mixed)))
                except (ValueError,KeyError,TypeError,AttributeError) as exc:
                    raise ValueError("invalid mixed review document") from exc
            if self.mixed.recipe().digest!=self.recipe_digest:
                raise ValueError("reviewed mixed recipe digest changed")
        if (type(self.desulfation_phase_ids) is not tuple or not self.desulfation_phase_ids
                or any(not isinstance(x,str) for x in self.desulfation_phase_ids)
                or len(set(self.desulfation_phase_ids))!=len(self.desulfation_phase_ids)
                or not set(self.desulfation_phase_ids)<={p.phase_id for p in self.phases}):
            raise ValueError("explicit DESULF phase identities required")

    def bind(self, identity: BudgetIdentity) -> BudgetPlan:
        if identity.recipe_digest!=self.recipe_digest:
            raise ValueError("reviewed recipe digest changed")
        return BudgetPlan(identity,self.program,self.phases,mixed=self.mixed)


def scope_limits_from_document(data):
    if not isinstance(data,dict) or set(data)!={"domain","max_wall_s","max_attempts"}:
        raise ValueError("invalid scope limits document")
    return ScopeLimits(DesulfationResearchDomain(**data["domain"]),
                       data["max_wall_s"],data["max_attempts"])


def phase_limits_from_document(data):
    if not isinstance(data,dict) or set(data)!={"phase_id","limits"}:
        raise ValueError("invalid phase limits document")
    return PhaseLimits(data["phase_id"],scope_limits_from_document(data["limits"]))


def reviewed_budget_from_document(data):
    legacy={"recipe_digest","program","phases","desulfation_phase_ids","review_reference"}
    if not isinstance(data,dict) or set(data) not in (legacy,legacy|{"mixed"}):
        raise ValueError("invalid reviewed budget plan document")
    if not isinstance(data["phases"],list) or not isinstance(data["desulfation_phase_ids"],list):
        raise ValueError("invalid reviewed phase list")
    return ReviewedBudgetPlan(data["recipe_digest"],scope_limits_from_document(data["program"]),
        tuple(phase_limits_from_document(p) for p in data["phases"]),
        tuple(data["desulfation_phase_ids"]),data["review_reference"],
        mixed=(__import__("runtime.discharge.mixed_plan",fromlist=["decode_mixed"])
               .decode_mixed(data.get("mixed"))))
