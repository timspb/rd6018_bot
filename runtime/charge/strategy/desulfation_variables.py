"""Module-owned variables for bounded intermediate DESULFATION."""

from __future__ import annotations

from runtime.config.variable_spec import ChangeEffect, OverridePolicy, VariableSpec


DESULFATION_DURATION_HOURS = VariableSpec(
    key="charge.desulfation.duration_hours",
    default=2.0,
    value_type=float,
    unit="h",
    description="Active DESULFATION duration before the recovery SAFE_WAIT transition.",
    owner="runtime.charge.strategy.desulfation",
    provenance="accepted production bounded intermediate recovery duration",
    override_policy=OverridePolicy.CONFIG_FILE,
    change_effect=ChangeEffect.RESTART_REQUIRED,
    minimum=0.0,
    maximum=24.0,
)

DESULFATION_BASE_VOLTAGE_V = VariableSpec(
    key="charge.desulfation.base_voltage_v",
    default=16.3,
    value_type=float,
    unit="V",
    description="DESULFATION base voltage before temperature compensation and recipe bounding.",
    owner="runtime.charge.strategy.desulfation",
    provenance="accepted production intermediate recovery target",
    override_policy=OverridePolicy.CONFIG_FILE,
    change_effect=ChangeEffect.RESTART_REQUIRED,
    minimum=12.0,
    maximum=17.5,
)

DESULFATION_CURRENT_C_RATE = VariableSpec(
    key="charge.desulfation.current_c_rate",
    default=0.02,
    value_type=float,
    unit="C",
    description="DESULFATION target current as a fraction of nominal battery capacity.",
    owner="runtime.charge.strategy.desulfation",
    provenance="accepted production intermediate recovery 0.02C rule",
    override_policy=OverridePolicy.CONFIG_FILE,
    change_effect=ChangeEffect.RESTART_REQUIRED,
    minimum=0.0,
    maximum=0.10,
)

DESULFATION_MIN_CURRENT_A = VariableSpec(
    key="charge.desulfation.minimum_target_current_a",
    default=0.1,
    value_type=float,
    unit="A",
    description="Minimum non-zero DESULFATION target current for very small declared capacities.",
    owner="runtime.charge.strategy.desulfation",
    provenance="accepted historical percent-of-capacity target floor",
    override_policy=OverridePolicy.CODE_DEFAULT_ONLY,
    change_effect=ChangeEffect.DEPLOY_REQUIRED,
    minimum=0.0,
    maximum=1.0,
)


def desulfation_duration_seconds() -> float:
    return float(DESULFATION_DURATION_HOURS.default) * 3600.0




# Opt-in D12.10/P09 native-recipe fields. Zero is an INACTIVE
# documentation/metadata default, NOT a recommended numeric setting.
# Both must be explicitly pinned to a reviewed Ca/Ca or EFB recovery
# recipe; an unknown model never inherits these research values.
DESULF_CC_BOUNDARY_V = VariableSpec(
    key="charge.desulfation.cc_boundary_v",
    default=0.0,
    value_type=float,
    unit="V",
    description="Reviewed measured CC voltage boundary for one lower-current alternative; zero disables.",
    owner="runtime.charge.strategy.desulfation",
    provenance="D12.10/P09, exact battery/method-specific source required",
    override_policy=OverridePolicy.CONFIG_FILE,
    change_effect=ChangeEffect.RESTART_REQUIRED,
    minimum=0.0,
    maximum=17.5,
)

DESULF_LOWER_CURRENT_C_RATE = VariableSpec(
    key="charge.desulfation.lower_current_c_rate",
    default=0.0,
    value_type=float,
    unit="C",
    description="Reviewed one-way lower-current alternative, never a new voltage or current increase.",
    owner="runtime.charge.strategy.desulfation",
    provenance="D12.10/P09, exact battery/method-specific source required",
    override_policy=OverridePolicy.CONFIG_FILE,
    change_effect=ChangeEffect.RESTART_REQUIRED,
    minimum=0.0,
    maximum=0.10,
)


__all__ = [
    "DESULFATION_BASE_VOLTAGE_V",
    "DESULFATION_CURRENT_C_RATE",
    "DESULFATION_DURATION_HOURS",
    "DESULFATION_MIN_CURRENT_A",
    "DESULF_CC_BOUNDARY_V",
    "DESULF_LOWER_CURRENT_C_RATE",
    "desulfation_duration_seconds",
]
