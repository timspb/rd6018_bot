"""One paired RD6018/BW600/XH operation through the EXISTING execution lock.

This is the callable adapter for the already-owned, serialized ExecutionPort.
It does not create a driver, second lock, scheduler, task, session, store or
independent authority. The installed real BW600/XH transport is intentionally
unavailable before physical A1-A7; existing owner supplies qualified live
InterlockFacts and performs physical command through its verified port.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from runtime.discharge.cdc_interlock import InterlockFacts, OutputState, Request, propose_next

_ENERGIZING=(Request.RD_ON,Request.BW_ON)
_SWITCHING=(Request.OPEN_PATH,Request.CLOSE_PATH)
_MUTATING=_ENERGIZING+_SWITCHING+(
    Request.RD_OFF,Request.BW_OFF,Request.STOP_ALL,
)


async def advance_paired_existing_owner(
    *, port: Any, goal: str, read_facts: Callable,
    dispatch: Callable, pending_switch: Callable,
    before_bw_on: Callable | None = None,
) -> Request:
    """One serialized decision, one original-owner dispatch, no replay.

    read_facts must gather the actual freshly qualified independent RD R18,
    load ON/OFF and XH path witnesses, not a local presumed command state.
    dispatch belongs to the existing action owner; command return is NOT
    interpreted here as proof of physical actuation. The next invocation
    needs independent refreshed facts and rechecks every interlock.
    """
    if (goal not in ("CHARGE","CHARGE_PREPARE","DISCHARGE","REST","STOP")
            or not callable(read_facts) or not callable(dispatch)
            or not callable(pending_switch)):
        raise ValueError("existing_guarded_operation_inputs_invalid")
    lock=getattr(port,"_guard_owner_lock",None)
    if lock is None or not callable(getattr(lock,"run",None)):
        raise ValueError("original_execution_port_guard_lock_required")

    async def once() -> Request:
        facts=await read_facts()
        request=propose_next("CHARGE" if goal=="CHARGE_PREPARE" else goal,facts)
        if goal=="CHARGE_PREPARE" and request is Request.RD_ON:
            return Request.HOLD  # the original Native owner enables RD
        # A previous switch command is not yet a physical contact witness.
        # Prevent repeated/reverse switch writes and all subsequent ON until
        # the owner's independent XH observation has retired that command.
        if pending_switch() is not False and request in (_SWITCHING+_ENERGIZING):
            return Request.HOLD
        if request in _ENERGIZING:
            if (not isinstance(facts,InterlockFacts)
                    or facts.admitted is not True
                    or facts.fresh is not True
                    or facts.safety_ok is not True):
                return Request.HOLD
            # Explicitly recheck opposite output and qualified XH state. The
            # original interlock's STOP-before-MAKE policy remains canonical.
            if request is Request.RD_ON and (
                facts.bw is not OutputState.OFF or facts.charge_path_ready is not True):
                return Request.HOLD
            if request is Request.BW_ON and (
                facts.rd is not OutputState.OFF or facts.nonconducting is not True):
                return Request.HOLD
        if request is Request.BW_ON and before_bw_on is not None:
            # CAPACITY owner binds the original untouched reducer attempt to
            # charge+REST before the same serialized dispatch. A refusal or
            # exception prevents the physical command, not just its report.
            if await before_bw_on() is not True:
                return Request.HOLD
        if request in _MUTATING:
            # One owner performs the actual request. An ambiguous timeout
            # must propagate to its existing containment path, never retry ON.
            await dispatch(request)
        return request

    return await lock.run(once)


__all__=["advance_paired_existing_owner"]
