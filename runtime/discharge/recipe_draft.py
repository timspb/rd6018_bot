"""D27 preview-only load steps for the existing charge recipe schema.

The research parser can normalize load_cc/load_cp/load_cr, but these actions
are deliberately NOT executable by the production charge recipe admission.
No BW600/XH hardware is accepted; no I/O, state store, timer or own runner.

Paper envelopes are candidate DK limits, NOT proven BW600-FX capabilities.
Real hardware bounds, actual local cutoff and dual-OFF review are independent
A1-A7 gates and are never inferred from these declared numeric fields.
Nor does an exported load_cc step qualify full-capacity Qout: an independent
complete model-specific charge and postcharge rest are required beforehand,
otherwise the observed Ah are at most remaining charge from unknown SOC.
A diagnostic load draft must never be treated as a treatment decision.
"""
from __future__ import annotations

from math import isclose

LOAD_ACTIONS = frozenset({"load_cc", "load_cp", "load_cr"})
LOAD_CONDITIONS = frozenset({
    "battery_voltage_lte", "discharge_ah_gte", "discharge_wh_gte",
})

# The prototype source uses these DK V2.0.5 candidate bounds; a real FX
# must be qualified separately and may have stricter limits.
_CANDIDATE_CURRENT_A = 30.0
_CANDIDATE_POWER_W = 150.0
_CANDIDATE_UPPER_V = 200.0


def _grid(value: float, unit: float) -> bool:
    return isclose(value / unit, round(value / unit),
                   rel_tol=0, abs_tol=1e-7)


def normalize_load(action: str, params: object, number) -> dict[str, float]:
    """Exact D27 draft-only load paper envelope and settings grid."""
    if action not in LOAD_ACTIONS or not isinstance(params, dict):
        raise ValueError("unsupported load preview action")
    target = {"load_cc": "target_a",
              "load_cp": "target_w",
              "load_cr": "target_ohm"}[action]
    required = {
        target, "cutoff_v", "upper_v", "current_upper_a",
        "power_upper_w", "local_time_s", "probe_limit_c", "mos_limit_c",
    }
    if set(params) != required:
        raise ValueError("load action requires exact reviewed paper envelope")
    parsed = {key: number(value, f"load.{key}", positive=True)
              for key, value in params.items()}
    low, high = parsed["cutoff_v"], parsed["upper_v"]
    current_cap, power_cap = parsed["current_upper_a"], parsed["power_upper_w"]
    if (not (1 <= low < high <= _CANDIDATE_UPPER_V)
            or current_cap > _CANDIDATE_CURRENT_A
            or power_cap > _CANDIDATE_POWER_W):
        raise ValueError("load draft exceeds candidate DK envelope")
    level = parsed[target]
    if action == "load_cc":
        current_max, power_max = level, high * level
    elif action == "load_cp":
        current_max, power_max = level / low, level
    else:
        current_max, power_max = high / level, high * high / level
    if current_max > current_cap or power_max > power_cap:
        raise ValueError("load setting exceeds declared independent bounds")
    # Research candidate must be exactly representable by BOTH candidate
    # USB and Wi-Fi formats; neither grid proves actual FX support.
    local_time = parsed["local_time_s"]
    if (local_time > 9959 * 36
            or not _grid(local_time, 60)
            or not _grid(local_time, 36)
            or not _grid(level, .01)
            or not _grid(low, .01)
            or not _grid(parsed["probe_limit_c"], 1)
            or not _grid(parsed["mos_limit_c"], 1)):
        raise ValueError("load target/timing unrepresentable on candidate wire")
    return parsed


def inspect_mixed_steps(steps: tuple[dict, ...]) -> tuple[str, ...]:
    """Require literal OFF before/after any energized direction change.

    This protects offline structural reasoning only; a literal OFF step does
    not prove physical RD/BW/XH OFF or authorize the next energizing step.
    """
    errors: list[str] = []
    if not steps or not any(s["action"] in LOAD_ACTIONS for s in steps):
        return ()
    if steps[0]["action"] != "off" or steps[-1]["action"] != "off":
        errors.append("mixed preview must begin and end with OFF")
    for i, item in enumerate(steps):
        action = item["action"]
        if action in LOAD_ACTIONS:
            if (i == 0 or i == len(steps) - 1
                    or steps[i - 1]["action"] != "off"
                    or steps[i + 1]["action"] != "off"):
                errors.append(f"step {i+1}: load draft requires OFF on both sides")
        if action == "set" and i > 0 and any(
                x["action"] in LOAD_ACTIONS for x in steps
        ) and (steps[i - 1]["action"] != "off"
               or i == len(steps) - 1
               or steps[i + 1]["action"] != "off"):
            errors.append(f"step {i+1}: charge in mixed preview needs OFF on both sides")
    return tuple(errors)
