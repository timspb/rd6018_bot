"""Single managed CC route through the original RD/BW/XH execution lock.

The front panel remains autonomous. The bot NEVER adopts an unowned RUN:
no DP104 OFF, target SET, mode change, automatic restart or XH switch
because of foreign/manual activity. Original D18 safety still acts on
operations *actually* owned by a reviewed managed session.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from application.bw600_guarded_operation import advance_paired_existing_owner
from runtime.discharge.cc_operation_ownership import (
    LoadAuthority, LoadOwnership,
)
from runtime.discharge.cdc_interlock import Request


async def advance_managed_cc_once(
    *, port: Any, goal: str, ownership: LoadOwnership,
    session_id: str, device_reference: str, native_generation: str,
    read_facts: Callable, dispatch: Callable, pending_switch: Callable,
    before_bw_on: Callable | None = None,
) -> Request:
    """Optional LOAD-only entrypoint; no new lock/driver/start authority.

    A binding is minted only by the existing admitted start transaction.
    Passing an unknown/manual/unbound operation returns HOLD *without*
    reading interlock facts or executing STOP_ALL, which could stop a
    user-started discharge from the BW600 front panel.
    """
    if goal not in ("DISCHARGE", "REST", "STOP"):
        raise ValueError("load_only_goal_required")
    if not isinstance(ownership, LoadOwnership):
        raise TypeError("explicit_load_ownership_required")
    if not ownership.permits_managed_configuration(
        session_id=session_id, device_reference=device_reference,
        native_generation=native_generation,
    ):
        return Request.HOLD
    # The original interlock and original execution owner remain mandatory.
    return await advance_paired_existing_owner(
        port=port, goal=goal, read_facts=read_facts,
        dispatch=dispatch, pending_switch=pending_switch,
        before_bw_on=before_bw_on,
    )
