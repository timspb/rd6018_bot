"""Operator custom-CC input contract. No Telegram, transport or hardware IO."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, ResolvedCC, Scope, resolve_cc,
)


@dataclass(frozen=True)
class CustomCCRequest:
    scope: Scope
    current_a: float
    cutoff_v: float
    max_minutes: float
    max_ah: float
    max_wh: float

    def __post_init__(self):
        if not isinstance(self.scope, Scope):
            raise ValueError("pack_or_cell_scope_required")
        for value in (self.current_a, self.cutoff_v, self.max_minutes,
                      self.max_ah, self.max_wh):
            if type(value) not in (float, int) or not isfinite(value) or value <= 0:
                raise ValueError("finite_positive_parameters_required")


def parse_custom_cc(command: str) -> CustomCCRequest:
    """Parse '/bwcc_set PACK 3,6 10,5 120 10 150' or CELL variant.

    All budgets are mandatory; current, voltage and energy limits still need
    qualification against the physical device by the *existing* owner.
    """
    parts = command.strip().split()
    if len(parts) != 7 or parts[0].lower().split("@")[0] != "/bwcc_set":
        raise ValueError("usage: /bwcc_set PACK|CELL I_A Ucut_V time_min max_Ah max_Wh")
    try:
        scope = Scope(parts[1].upper())
        numbers = [float(token.replace(",", ".")) for token in parts[2:]]
        return CustomCCRequest(scope, *numbers)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid_CC_units_or_parameters") from exc


@dataclass(frozen=True)
class CustomCCDraft:
    """An inert plan, not an accepted session or a hardware START receipt."""
    profile: ResolvedCC
    max_wall_s: float
    max_ah: float
    max_wh: float
    requires_hardware_admission: bool = True


def resolve_custom_draft(source: BatteryCCSource, request: CustomCCRequest) -> CustomCCDraft:
    profile = resolve_cc(
        source, CCSelection(
            request.scope, ProfileKind.CUSTOM,
            current_a=request.current_a, cutoff_v=request.cutoff_v,
        ),
    )
    return CustomCCDraft(
        profile=profile, max_wall_s=request.max_minutes * 60.,
        max_ah=request.max_ah, max_wh=request.max_wh,
    )
