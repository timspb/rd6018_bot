"""Nonrenewable edge command deadline for the ORIGINAL reviewed DESULF owner.

This reuses the already-installed ESP finish-watchdog transport and the SAME
ExecutionPort. It is an additional OFF-command deadline, never a proof of
physical through-OFF containment: dead ESP / broken Modbus remain unbounded.
Physical dose admission remains owned by the independent reviewed budget
source and original Step ledger. No new output writer or scheduler.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import floor, isfinite
from uuid import uuid4

from runtime.charge.programs.recipe_engine import RecipeStepStop


@dataclass
class DesulfEdgeDeadline:
    request_id: str
    budget_ms: int
    armed: bool = False
    attempted: bool = True
    cleared: bool = False


def edge_deadline_required(host) -> bool:
    from application.research_desulf_existing_owner import OriginalDesulfBudgetSource

    source = getattr(host, "_research_desulf_budget_source", None)
    return (isinstance(source, OriginalDesulfBudgetSource)
            and source.edge_deadline_required is True)


def reserve_edge_deadline_ms(*, max_wall_s: float,
                             independently_proven_off_upper_s: float,
                             firmware_max_ms: int = 7200000) -> int | None:
    """One ARM before any DESULF SET; no renewal and no 900 s lease credit."""
    if (type(max_wall_s) not in (int, float)
            or type(independently_proven_off_upper_s) not in (int, float)
            or not isfinite(max_wall_s)
            or not isfinite(independently_proven_off_upper_s)
            or max_wall_s <= 0 or independently_proven_off_upper_s <= 0
            or type(firmware_max_ms) is not int
            or not 10000 <= firmware_max_ms <= 7200000):
        return None
    # Reserve one whole second for deadline rounding and edge interval phase.
    budget_ms = floor(min(
        firmware_max_ms / 1000,
        max_wall_s - independently_proven_off_upper_s - 1.,
    ) * 1000)
    return budget_ms if 10000 <= budget_ms <= firmware_max_ms else None


def _valid_live(live, *, request_id: str, expected_armed: bool,
                budget_ms: int | None = None) -> bool:
    if (not isinstance(live, dict)
            or live.get("source") != "esp_native_api"
            or live.get("request_id") != request_id
            or live.get("armed") is not expected_armed
            or live.get("tripped") is not False
            or type(live.get("generation")) is not int
            or live["generation"] < 0
            or type(live.get("connection_generation")) is not int
            or live["connection_generation"] < 0
            or type(live.get("remaining_s")) not in (int, float)
            or not isfinite(live["remaining_s"])):
        return False
    if expected_armed:
        return bool(0 < live["remaining_s"]
                    <= (budget_ms / 1000 if budget_ms is not None else float("inf")))
    return live["remaining_s"] == 0


async def arm_original_desulf_deadline(host, *, binding, port):
    """Call only before first SET under the original serialized charge tick."""
    if not edge_deadline_required(host):
        return
    if getattr(host, "_research_desulf_edge_deadline", None) is not None:
        raise RecipeStepStop("SAFETY_STOP")
    if (getattr(host, "_research_stage_binding", None) is not binding
            or getattr(binding, "reviewed_budget", None) is None
            or binding.port is not port
            or binding.session.state.step is not None
            or binding.session.state.pending is not None
            or binding.session.restored_inactive):
        raise RecipeStepStop("SAFETY_STOP")
    from application.recovery_budget_store import read_budget

    identity = binding.reviewed_budget.identity
    _, ledger = await read_budget(identity)
    if (ledger.reviewed is not True or ledger.pending is not None
            or ledger.halt is not None or ledger.retirement is not None
            or ledger.invalid_reason is not None
            or ledger.plan.identity != identity):
        raise RecipeStepStop("SAFETY_STOP")
    upper = getattr(host, "_research_desulf_edge_off_upper_s", None)
    budget = reserve_edge_deadline_ms(
        max_wall_s=ledger.plan.program.max_wall_s,
        independently_proven_off_upper_s=upper)
    operation = getattr(port, "execute_model_finish_watchdog_action", None)
    if budget is None or not callable(operation):
        raise RecipeStepStop("SAFETY_STOP")
    request_id = "desulf-" + uuid4().hex
    guard = DesulfEdgeDeadline(request_id, budget)
    # This latch precedes any async action: an ambiguous ARM is never retried.
    host._research_desulf_edge_deadline = guard
    receipt = await operation(action="arm", request_id=request_id, budget_ms=budget)
    if not _valid_live(receipt, request_id=request_id, expected_armed=True,
                       budget_ms=budget):
        raise RecipeStepStop("SAFETY_STOP")
    guard.armed = True


async def inspect_original_desulf_deadline(host, *, port):
    """Observe current Native state; losing a deadline prohibits another SET.

    Caller must still request OFF even if the observation is unavailable.
    """
    if not edge_deadline_required(host):
        return
    guard = getattr(host, "_research_desulf_edge_deadline", None)
    if not isinstance(guard, DesulfEdgeDeadline) or not guard.armed or guard.cleared:
        raise RecipeStepStop("SAFETY_STOP")
    reader = getattr(port, "read_model_finish_watchdog", None)
    if not callable(reader):
        raise RecipeStepStop("SAFETY_STOP")
    live = await reader()
    if not _valid_live(live, request_id=guard.request_id,
                       expected_armed=True, budget_ms=guard.budget_ms):
        raise RecipeStepStop("LIMIT_STOP")


async def clear_original_desulf_deadline(host, *, binding, port,
                                         physical_terminal_completed: bool):
    """Clear once *after* original budget RETIRE + independent terminal OFF."""
    if not edge_deadline_required(host):
        return True
    guard = getattr(host, "_research_desulf_edge_deadline", None)
    if (not physical_terminal_completed or
            not isinstance(guard, DesulfEdgeDeadline)
            or not guard.armed or guard.cleared
            or binding.port is not port
            or binding.session.state.completed is not True
            or binding.session.state.pending is not None):
        return False
    operation = getattr(port, "execute_model_finish_watchdog_action", None)
    if not callable(operation):
        return False
    # A missing/ambiguous CLEAR leaves edge ON-inhibit in place; no retries.
    guard.armed = False
    receipt = await operation(action="clear", request_id=guard.request_id)
    if not _valid_live(receipt, request_id=guard.request_id, expected_armed=False):
        return False
    guard.cleared = True
    return True


__all__ = [
    "DesulfEdgeDeadline", "edge_deadline_required", "reserve_edge_deadline_ms",
    "arm_original_desulf_deadline", "inspect_original_desulf_deadline",
    "clear_original_desulf_deadline",
]
