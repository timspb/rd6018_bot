"""Shared numerical primitives for CC/CV extrema and reversal evidence.

The caller owns its measurement window and supplies its established
threshold/confirmation policy. Manual absolute-boundary arithmetic and
automatic difference arithmetic intentionally remain distinct conventions;
neither converts an operator condition into chemical completion.
"""
from __future__ import annotations
from dataclasses import dataclass


def extreme_updated(reference, value, *, minimum: bool, hysteresis: float=0.) -> bool:
    if reference is None:
        return True
    return value < reference-hysteresis if minimum else value > reference+hysteresis


def reversal_delta(reference, value, *, minimum: bool):
    return value-reference if minimum else reference-value


def reversal_reached(reference, value, threshold, *, minimum: bool,
                     absolute_boundary: bool=False) -> bool:
    if absolute_boundary:
        return value>=reference+threshold if minimum else value<=reference-threshold
    return reversal_delta(reference,value,minimum=minimum)>=threshold


@dataclass(frozen=True)
class Confirmation:
    count: int
    last_at: float | None


def advance_confirmation(state: Confirmation, *, now: float, spacing: float,
                         candidate: bool, reset: bool, clear_clock_on_reset: bool) -> Confirmation:
    """Count at most one eligible observation, preserving caller reset policy."""
    if not candidate:
        if reset:
            return Confirmation(0,None if clear_clock_on_reset else state.last_at)
        return state
    if state.last_at is not None and not now-state.last_at>=spacing:
        return state
    return Confirmation(state.count+1,now)
