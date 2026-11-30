"""D12.10 P09: independently selected *decrease-only* DESULF workpoint.

No numerical limits are invented: both the lower C-rate and the CC boundary
must be present in an immutable pinned native recipe. This module never
actuates, polls, authorizes START or owns a clock/budget/queue.

P09 is a one-way current reduction at observed CC voltage boundary; it does
not diagnose sulfate dissolution and cannot escalate voltage or current.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from collections.abc import Mapping


class WorkpointAction(str, Enum):
    HOLD = "HOLD"
    LOWER_CURRENT = "LOWER_CURRENT"
    REVIEW = "REVIEW"


@dataclass(frozen=True)
class WorkpointResult:
    action: WorkpointAction
    reason: str
    current_a: float | None = None

    def metadata(self) -> dict:
        return {
            "action": self.action.value,
            "reason": self.reason,
            "target_current_a": self.current_a,
            "observed_function": "UNKNOWN",
            "actuator_authority": False,
        }


def _number(value) -> float | None:
    if type(value) not in (int, float) or not isfinite(value):
        return None
    return float(value)


def decide_lower_current(
    *, exposure: Mapping | None, pinned_parameters: Mapping,
    capacity_ah: float, original_current_a: float,
    profile: str, intent: str, current_stage: str,
) -> WorkpointResult:
    """Decide only when a *qualified* same-generation Native CC observation exists.

    A qualified observed Iset already at the alternative is an idempotent
    HOLD, not a new command. Mode CV, stale/replayed evidence and unknown
    programming mean HOLD without automatic escalation. Upstream safety
    STOP and finite stage budget always take precedence in the stage owner.
    """
    hold = lambda reason: WorkpointResult(WorkpointAction.HOLD, reason)
    if profile not in {"Ca/Ca", "EFB"} or intent not in {"recovery", "conditioning"}:
        return hold("p09_not_applicable_to_chemistry_or_intent")
    if current_stage != "DESULFATION":
        return hold("p09_not_desulfation")
    if not isinstance(pinned_parameters, Mapping):
        return hold("p09_pinned_parameters_missing")
    if not {"cc_boundary_v", "lower_current_c_rate"} <= set(pinned_parameters):
        return hold("p09_not_selected_by_reviewed_recipe")
    boundary = _number(pinned_parameters.get("cc_boundary_v"))
    rate = _number(pinned_parameters.get("lower_current_c_rate"))
    capacity = _number(capacity_ah)
    original = _number(original_current_a)
    if boundary == 0.0 and rate == 0.0:
        return hold("p09_explicitly_disabled")
    if (boundary is None or boundary <= 0
            or rate is None or rate <= 0
            or capacity is None or capacity <= 0
            or original is None or original <= 0):
        return WorkpointResult(WorkpointAction.REVIEW, "p09_reviewed_numbers_invalid")
    target = capacity * rate
    # RD native 0.01A resolution; refuse a rounded non-reduction or below
    # the existing hardware minimum, rather than invent a new safe floor.
    from runtime.charge.strategy.main_current_guard import (
        HARDWARE_CURRENT_FLOOR_A, READBACK_TOLERANCE_A,
    )
    if (target < HARDWARE_CURRENT_FLOOR_A or target >= original
            or original-target <= READBACK_TOLERANCE_A
            or abs(target*100-round(target*100)) > 1e-7):
        return WorkpointResult(WorkpointAction.REVIEW, "p09_not_a_reducing_workpoint")
    # P08: a *known* interrupted/transition window cannot justify a new
    # workpoint. It is not, by itself, loss of mandatory Native evidence:
    # keep observing inside the original finite stage and safety envelope.
    if (isinstance(exposure, Mapping)
            and exposure.get("valid") is True
            and exposure.get("native_fresh") is True
            and exposure.get("interrupted") is True):
        return hold("p08_transition_observe_no_adaptation")
    if (not isinstance(exposure, Mapping)
            or exposure.get("valid") is not True
            or exposure.get("native_fresh") is not True
            or exposure.get("interrupted") is not False):
        return hold("p09_native_window_unqualified")
    fields = exposure.get("fields")
    if not isinstance(fields, Mapping):
        return hold("p09_native_fields_missing")
    def measured(key):
        row = fields.get(key)
        return _number(row.get("value")) if isinstance(row, Mapping) else None
    if measured("output_state_code_v2") != 1.0 or measured("regulation_code") != 1.0:
        return hold("p09_not_observed_cc_output")
    voltage = measured("voltage")
    ceiling = measured("set_voltage_readback_v2")
    readback = measured("set_current_readback_v2")
    if voltage is None or ceiling is None or readback is None:
        return hold("p09_native_setpoint_missing")
    if boundary > ceiling or voltage < boundary:
        return hold("p09_cc_boundary_not_established")
    from runtime.charge.strategy.main_current_guard import READBACK_TOLERANCE_A
    if abs(readback - target) <= READBACK_TOLERANCE_A:
        return hold("p09_lower_workpoint_already_observed")
    if abs(readback - original) > READBACK_TOLERANCE_A or readback <= target:
        return hold("p09_original_workpoint_not_verified")
    return WorkpointResult(WorkpointAction.LOWER_CURRENT,
                           "p09_native_cc_boundary_pinned_lower_i",
                           target)
