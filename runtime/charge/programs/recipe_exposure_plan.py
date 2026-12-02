"""Non-authoritative planned exposure for existing SET/OFF/WAIT recipes.

This is deterministic Recipe Studio feedback, not a physical timed-off
guarantee, and cannot replace the original session/hardware limits.
"""
from __future__ import annotations

from math import isfinite
from .recipe_schema import Recipe


def planned_exposure(recipe: Recipe) -> dict:
    if not isinstance(recipe, Recipe):
        raise ValueError("canonical recipe required")
    total = set_s = charge = energy = 0.0
    timed = 0
    conditional = 0
    for step in recipe.steps:
        predicate = next(iter(step["until"]))
        duration = (step["until"]["after_seconds"]
                    if predicate == "after_seconds"
                    else step["timeout_seconds"])
        total += duration
        if predicate == "after_seconds":
            timed += 1
        else:
            conditional += 1
        if step["action"] == "set":
            set_s += duration
            current = step["params"]["current_a"]
            voltage = step["params"]["voltage_v"]
            charge += current * duration / 3600.
            energy += voltage * current * duration / 3600.
    if not all(isfinite(value) for value in (total,set_s,charge,energy)):
        raise ValueError("planned recipe exposure is not finite")
    return {
        "planned_max_step_time_s": total,
        "planned_max_set_time_s": set_s,
        "nominal_setpoint_charge_ah": charge,
        "nominal_setpoint_energy_wh": energy,
        "timed_steps": timed, "conditional_steps": conditional,
        "physical_off_latency_included": False,
        "physical_exposure_limit_proven": False,
    }


__all__ = ["planned_exposure"]
