"""Pure, versioned user charge recipes; no hardware execution or global settings."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any, Mapping

CONDITIONS = frozenset({"voltage_gte", "voltage_lte", "current_gte",
                        "current_lte", "temperature_gte", "temperature_lte"})
ACTIONS = frozenset({"set", "off", "wait"})
MAX_STEPS = 128


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    version: int
    steps: tuple[dict[str, Any], ...]
    digest: str
    # A source-only preview may contain load steps, but no existing
    # charge-session owner is permitted to execute that recipe.
    draft_only: bool = False


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: finite number required")
    n = float(value)
    if not math.isfinite(n) or (positive and n <= 0):
        raise ValueError(f"{label}: invalid number")
    return n

def parse_recipe(document: Mapping[str, Any], *,
                 max_voltage_v: float, max_current_a: float,
                 allow_load_draft: bool = False) -> Recipe:
    """Validate structure and hardware ceilings; never execute the recipe."""
    if type(allow_load_draft) is not bool:
        raise ValueError("allow_load_draft must be bool")
    if not isinstance(document, Mapping):
        raise ValueError("recipe must be a mapping")
    recipe_id = document.get("id")
    version = document.get("version")
    steps = document.get("steps")
    if not isinstance(recipe_id, str) or not recipe_id or len(recipe_id) > 80:
        raise ValueError("invalid recipe id")
    if not all(c.isascii() and (c.isalnum() or c in "-_") for c in recipe_id):
        raise ValueError("recipe id must be ASCII alphanumeric/dash/underscore")
    if type(version) is not int or version < 1:
        raise ValueError("invalid recipe version")
    if not isinstance(steps, list) or not (1 <= len(steps) <= MAX_STEPS):
        raise ValueError("invalid recipe steps")
    ceiling_v = _number(max_voltage_v, "voltage ceiling", positive=True)
    ceiling_i = _number(max_current_a, "current ceiling", positive=True)
    normalized = []
    if allow_load_draft:
        from runtime.discharge.recipe_draft import (
            LOAD_ACTIONS, LOAD_CONDITIONS, normalize_load, inspect_mixed_steps,
        )
    else:
        LOAD_ACTIONS = LOAD_CONDITIONS = frozenset()
    draft_only = False
    for index, raw in enumerate(steps):
        if not isinstance(raw, Mapping) or set(raw) not in ({"action", "params", "until"}, {"action", "params", "until", "timeout_seconds"}):
            raise ValueError(f"step {index}: expected action, params and until")
        action, params, until = raw["action"], raw["params"], raw["until"]
        if (action not in ACTIONS and action not in LOAD_ACTIONS) or not isinstance(params, Mapping):
            raise ValueError(f"step {index}: invalid action")
        if action in LOAD_ACTIONS:
            clean_params = normalize_load(action, dict(params), _number)
            draft_only = True
        elif action == "set":
            if set(params) != {"voltage_v", "current_a"}:
                raise ValueError(f"step {index}: set requires voltage_v,current_a")
            v = _number(params["voltage_v"], "voltage", positive=True)
            i = _number(params["current_a"], "current", positive=True)
            if v > ceiling_v or i > ceiling_i:
                raise ValueError(f"step {index}: hardware ceiling exceeded")
            clean_params = {"voltage_v": v, "current_a": i}
        elif action == "wait":
            if params:
                raise ValueError(f"step {index}: wait must not set hardware")
            clean_params = {}
        else:
            if params:
                raise ValueError(f"step {index}: off must not set hardware")
            clean_params = {}
        if not isinstance(until, Mapping) or len(until) != 1:
            raise ValueError(f"step {index}: one transition condition required")
        predicate, value = next(iter(until.items()))
        if predicate != "after_seconds" and predicate not in CONDITIONS:
            if action not in LOAD_ACTIONS or predicate not in LOAD_CONDITIONS:
                raise ValueError(f"step {index}: unsupported condition")
        if action in LOAD_ACTIONS and predicate != "after_seconds" and predicate not in LOAD_CONDITIONS:
            raise ValueError(f"step {index}: load draft needs discharge endpoint")
        threshold = _number(value, predicate,
                            positive=(predicate == "after_seconds" or action in LOAD_ACTIONS))
        if action in LOAD_ACTIONS:
            if predicate == "battery_voltage_lte" and threshold != clean_params["cutoff_v"]:
                raise ValueError(f"step {index}: load voltage endpoint must match local cutoff")
            if predicate != "after_seconds" and "timeout_seconds" not in raw:
                raise ValueError(f"step {index}: load sensor condition needs timeout")
        step = {"action": action, "params": clean_params, "until": {predicate: threshold}}
        if "timeout_seconds" in raw:
            if predicate == "after_seconds":
                raise ValueError(f"step {index}: timed step already has a finite duration")
            step["timeout_seconds"] = _number(raw["timeout_seconds"], "timeout_seconds", positive=True)
        normalized.append(step)
    if draft_only:
        faults = inspect_mixed_steps(tuple(normalized))
        if faults:
            raise ValueError("invalid mixed draft: " + "; ".join(faults))
    return Recipe(recipe_id, version, tuple(normalized),
                  recipe_content_digest(recipe_id,version,normalized),
                  draft_only=draft_only)


def recipe_content_digest(recipe_id,version,steps):
    """Same canonical content identity used by parsing and live binding."""
    canonical = {"id": recipe_id, "version": version, "steps": steps}
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"),allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()
