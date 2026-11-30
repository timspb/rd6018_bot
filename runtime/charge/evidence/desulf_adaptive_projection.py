"""D08 scientific P01-P12 candidate in the EXISTING DESULF stage owner.

This optional typed witness is produced only by an explicit research model,
not by live telemetry or a freeform recipe. The output is read-only analysis,
never a new executor, source of setpoints, or physical budget grant.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from runtime.charge.strategy.adaptive_desulf_sequence import (
    AdaptiveDisposition,choose_adaptive_desulf_operation,
)
from runtime.charge.strategy.desulfation import DesulfationExposure
from runtime.charge.strategy.recovery_method_policy import RecoveryMethodContext
from runtime.charge.strategy.recovery_budget_ledger import BudgetLedger


@dataclass(frozen=True)
class DesulfScientificSnapshot:
    context: RecoveryMethodContext
    exposure: DesulfationExposure
    ledger: BudgetLedger
    independent_rest_comparable: bool = False
    source: str = "SYNTHETIC_OFFLINE"


def project_current_desulf_science(host: Any) -> dict[str, Any] | None:
    """Report a pinned, typed research candidate at the actual stage boundary.

    This is deliberately not auto-populated from real output telemetry. The
    effective physical RECOVERY ledger/source admission is unfinished and
    must not be impersonated by a hand-crafted source or an old review.
    """
    sample=getattr(host,"_desulf_scientific_snapshot",None)
    if sample is None:
        return None
    if not isinstance(sample,DesulfScientificSnapshot):
        return {"disposition":"STOP","rule":"P02",
                "reason":"scientific_snapshot_invalid","may_actuate":False}
    ledger=sample.ledger
    if (sample.source!="SYNTHETIC_OFFLINE"
            or not isinstance(ledger,BudgetLedger)
            or not isinstance(sample.exposure,DesulfationExposure)
            or not isinstance(sample.context,RecoveryMethodContext)
            or type(sample.independent_rest_comparable) is not bool):
        return {"disposition":"STOP","rule":"P02",
                "reason":"scientific_snapshot_invalid","may_actuate":False}
    identity=ledger.plan.identity
    review=getattr(host,"_service_review_binding",None)
    selected=getattr(host,"_native_recipe_session_selection",None)
    if (identity.session_id!=getattr(host,"_v2_trace_session_id",None)
            or identity.battery_id!=getattr(host,"_v2_battery_id",None)
            or review is None or identity.review_id!=getattr(review,"review_id",None)
            or identity.recipe_scope!=getattr(review,"scope",None)
            or selected is None or identity.recipe_digest!=getattr(selected,"content_sha256",None)
            or sample.source!="SYNTHETIC_OFFLINE"):
        return {"disposition":"STOP","rule":"P05",
                "reason":"scientific_snapshot_session_binding_mismatch",
                "may_actuate":False}
    phases=[p for p in ledger.plan.phases if "DESULF" in p.phase_id.upper()]
    if len(phases)!=1:
        return {"disposition":"STOP","rule":"P02",
                "reason":"scientific_desulf_phase_ambiguous","may_actuate":False}
    try:
        result=choose_adaptive_desulf_operation(
            phases[0].limits.domain,sample.exposure,
            context=sample.context,ledger=ledger,
            independent_rest_comparable=sample.independent_rest_comparable)
        return {**result.metadata(),"source":"SYNTHETIC_OFFLINE",
                "live_input_qualified":False}
    except (ValueError,TypeError,AttributeError):
        return {"disposition":"STOP","rule":"P02",
                "reason":"scientific_projection_invalid","may_actuate":False}


__all__=["DesulfScientificSnapshot","project_current_desulf_science"]
