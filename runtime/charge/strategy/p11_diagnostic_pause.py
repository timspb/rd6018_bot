"""D12.10/P11: admit only an explicit, reviewed OFF diagnostic alternative.

This policy is not a second stage owner. It validates a one-shot request and
existing bounded research decision; the original DESULF runtime owns STOP/OFF.
No automatic resumption, experimental setpoints, or fabricated measurements.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping

from runtime.charge.strategy.desulfation import (
    DesulfationAction, DesulfationExposure, DesulfationResearchDomain,
)
from runtime.charge.strategy.recovery_method_policy import (
    RecoveryMethodContext, decide_research_operation,
)


@dataclass(frozen=True)
class P11DiagnosticPauseRequest:
    session_id: str
    battery_id: str
    review_id: int
    recipe_scope: str
    timestamp_s: float
    domain: DesulfationResearchDomain
    exposure: DesulfationExposure
    context: RecoveryMethodContext


def evaluate_p11_diagnostic_pause(
    request: P11DiagnosticPauseRequest | None, *,
    session_id: str | None, battery_id: str | None,
    review_id: int | None, recipe_scope: str | None,
    timestamp_s: float, native_exposure: Mapping[str, Any] | None,
) -> str | None:
    """Return a P11 reason only for a matching, independently reviewed OFF.

    This is deliberately STOP-only. Its result NEVER authorizes a new Output
    ON or a resumed phase; physical OFF evidence belongs to ExecutionPort.
    Missing or contradictory proof is not a P11 request, not a bypass of the
    existing independent Safety and finite DESULF stage.
    """
    if request is None or not isinstance(request, P11DiagnosticPauseRequest):
        return None
    if (not session_id or not battery_id or not recipe_scope
            or type(review_id) is not int or review_id <= 0
            or request.session_id != session_id
            or request.battery_id != battery_id
            or request.review_id != review_id
            or request.recipe_scope != recipe_scope
            or type(request.timestamp_s) not in (int, float)
            or type(timestamp_s) not in (int, float)
            or not math.isfinite(request.timestamp_s)
            or not math.isfinite(timestamp_s)
            or request.timestamp_s != timestamp_s):
        return None
    if not isinstance(native_exposure, Mapping):
        return None
    if (native_exposure.get("valid") is not True
            or native_exposure.get("native_fresh") is not True
            or native_exposure.get("interrupted") is not False):
        return None
    fields = native_exposure.get("fields")
    if not isinstance(fields, Mapping):
        return None
    try:
        def native(key: str) -> float:
            row = fields[key]
            value = row["value"]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("unqualified native value")
            return float(value)
        point = request.exposure
        if (not isinstance(point, DesulfationExposure)
                or not isinstance(request.domain, DesulfationResearchDomain)
                or not isinstance(request.context, RecoveryMethodContext)
                or point.valid is not True or point.safe is not True
                or native("output_state_code_v2") != 1.0
                or point.mode != ("CC" if native("regulation_code") == 1.0 else "CV")
                or native("regulation_code") not in (0.0, 1.0)
                or abs(point.actual_voltage_v - native("voltage")) > 1e-6
                or abs(point.actual_current_a - native("current")) > 1e-6
                or abs(point.confirmed_target.voltage_v - native("set_voltage_readback_v2")) > 1e-6
                or abs(point.confirmed_target.current_a - native("set_current_readback_v2")) > 1e-6):
            return None
        decision = decide_research_operation(
            request.domain, point, context=request.context)
        if (decision.rule == "P11"
                and decision.decision.action is DesulfationAction.PAUSE_OFF
                and decision.target is None):
            return "desulfation_p11_diagnostic_off_review"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None
    return None


__all__ = ["P11DiagnosticPauseRequest", "evaluate_p11_diagnostic_pause"]
