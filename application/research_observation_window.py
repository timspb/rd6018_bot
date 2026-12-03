"""Retain only the actual scientific predicate horizon for the D34 owner.

The original research-condition evaluator remains the sole analytical owner.
A nested AND/OR rule is not a request to retain every native callback for
the entire stage lifetime. No arbitrary 2400-sample scientific cutoff.
"""
from __future__ import annotations

from collections.abc import Mapping


def scientific_window_horizon(stage):
    if not isinstance(stage,Mapping) or not isinstance(stage.get("limits"),Mapping):
        raise ValueError("reviewed canonical research stage required")
    gap=stage["limits"].get("max_sample_gap_s",10.)
    completion=stage.get("completion") or {}
    goal=completion.get("goal")

    def recurse(rule):
        if not isinstance(rule,Mapping):
            return 0.
        if "all" in rule or "any" in rule:
            children=rule["all"] if "all" in rule else rule["any"]
            return max((recurse(item) for item in children),default=0.)
        if "field" not in rule:
            return 0.
        return max(rule.get("hold_s",0.),rule.get("window_s",0.),
                   rule.get("max_gap_s",0.))

    return max(gap,recurse(goal))


__all__=["scientific_window_horizon"]
