"""BW600 CC profile resolution, pure domain module; no hardware authority.

STANDARD means calculated C20 electrical settings, not GOST certification.
A real START requires independent admission, preparation and metrology.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class Scope(str, Enum):
    PACK = "PACK"
    CELL = "CELL"


class ProfileKind(str, Enum):
    STANDARD = "STANDARD"
    CUSTOM = "CUSTOM"


@dataclass(frozen=True)
class BatteryCCSource:
    battery_id: str
    c20_ah: float
    series_cells: int
    nominal_pack_v: float
    profile_reference: str
    # Must be validated against exact battery/model/method; not arbitrary
    # universal cutoff for batteries outside the reviewed C20 method.
    c20_pack_cutoff_v: float = 10.5

    def __post_init__(self):
        if not self.battery_id.strip() or not self.profile_reference.strip():
            raise ValueError("battery_id_and_profile_reference_required")
        if type(self.series_cells) is not int or self.series_cells <= 0:
            raise ValueError("valid_series_cells_required")
        for value in (self.c20_ah, self.nominal_pack_v, self.c20_pack_cutoff_v):
            if type(value) not in (int, float) or not isfinite(value) or value <= 0:
                raise ValueError("finite_positive_battery_profile_required")
        if self.c20_pack_cutoff_v >= self.nominal_pack_v:
            raise ValueError("invalid_nominal_and_cutoff")


@dataclass(frozen=True)
class CCSelection:
    scope: Scope
    kind: ProfileKind
    # Custom values are mandatory only for CUSTOM; independent hard limits
    # are supplied by the existing safety/ExecutionPort admission.
    current_a: float | None = None
    cutoff_v: float | None = None


@dataclass(frozen=True)
class ResolvedCC:
    battery_id: str
    scope: Scope
    kind: ProfileKind
    current_a: float
    cutoff_v: float
    source_reference: str
    series_cells: int
    normative_claim: bool = False  # calculation alone never proves GOST
    start_authorized: bool = False  # pure resolver must never authorize load


def resolve_cc(source: BatteryCCSource, selection: CCSelection) -> ResolvedCC:
    if not isinstance(source, BatteryCCSource) or not isinstance(selection, CCSelection):
        raise TypeError("typed_source_and_selection_required")
    if not isinstance(selection.scope, Scope) or not isinstance(selection.kind, ProfileKind):
        raise ValueError("known_scope_and_kind_required")
    if selection.kind is ProfileKind.STANDARD:
        if selection.current_a is not None or selection.cutoff_v is not None:
            raise ValueError("standard_setpoints_are_derived_not_overridden")
        # No capacity division: series elements have the same Ah rating.
        current_a = source.c20_ah / 20
        cutoff_v = source.c20_pack_cutoff_v / (
            source.series_cells if selection.scope is Scope.CELL else 1
        )
    else:
        if selection.current_a is None or selection.cutoff_v is None:
            raise ValueError("custom_requires_both_setpoints")
        current_a, cutoff_v = selection.current_a, selection.cutoff_v
    for value in (current_a, cutoff_v):
        if type(value) not in (int, float) or not isfinite(value) or value <= 0:
            raise ValueError("cc_setpoint_must_be_finite_positive")
    nominal = (source.nominal_pack_v / source.series_cells
               if selection.scope is Scope.CELL else source.nominal_pack_v)
    if cutoff_v >= nominal:
        raise ValueError("cutoff_must_be_below_nominal_voltage")
    return ResolvedCC(
        battery_id=source.battery_id, scope=selection.scope, kind=selection.kind,
        current_a=float(current_a), cutoff_v=float(cutoff_v),
        source_reference=source.profile_reference, series_cells=source.series_cells,
    )


def menu_modes() -> tuple[tuple[str, Scope, ProfileKind], ...]:
    """Declarative choices for existing Telegram UI adapter, never a new bot."""
    return (
        ("По ГОСТ", Scope.PACK, ProfileKind.STANDARD),
        ("Произвольный", Scope.PACK, ProfileKind.CUSTOM),
        ("Одна банка · по ГОСТ", Scope.CELL, ProfileKind.STANDARD),
        ("Одна банка · произвольный", Scope.CELL, ProfileKind.CUSTOM),
    )
