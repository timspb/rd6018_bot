"""Reserve nonrenewable ESP FINISH watchdog duration from the exact model.

Budget starts BEFORE the first FINISH ON and is never renewed by the 900 s
managed lease. Accounting uses model worst-case I/V, not transferred Ah or
raw CV flag. Hardware expiry only requests Modbus OFF: its observed physical
stop latency must be bench qualified before granting positive admission.
"""
from __future__ import annotations

from math import floor,isfinite

from runtime.charge.strategy.manufacturer_finish_program import FinishProgram


def reserve_finish_watchdog_ms(
    program:FinishProgram, *,
    qualified_through_off_upper_s:float,
    installed_firmware_max_ms:int=7200000,
)->int|None:
    if (not isinstance(program,FinishProgram)
            or type(qualified_through_off_upper_s) not in (int,float)
            or not isfinite(qualified_through_off_upper_s)
            or qualified_through_off_upper_s<=0
            or type(installed_firmware_max_ms) is not int
            or not 10000<=installed_firmware_max_ms<=7200000):
        return None

    # Every bound must hold even if the device draws maximum permitted I/V
    # uninterrupted from ARM until deadline+observed worst-case OFF response.
    # Reserve one whole second for integer rounding and edge interval phase.
    model_limit_s=min(
        program.max_wall_s,program.max_possible_on_s,
        program.max_charge_ah*3600/program.current_upper_a,
        program.max_charge_wh*3600/(
            program.voltage_upper_v*program.current_upper_a),
    )
    budget_s=min(
        installed_firmware_max_ms/1000,
        model_limit_s-qualified_through_off_upper_s-1.,
    )
    # ARM service accepts at least 10 s; never round upward to exceed model.
    budget_ms=floor(budget_s*1000)
    return budget_ms if 10000<=budget_ms<=installed_firmware_max_ms else None


def finish_watchdog_covers_endpoint_hold(
    program:FinishProgram, *, qualified_through_off_upper_s:float,
    installed_firmware_max_ms:int=7200000,
)->bool:
    """Necessary, not sufficient, time compatibility for model FINISH.

    A short watchdog budget may still be reserved for containment, but cannot
    be used to claim that a longer manufacturer endpoint is attainable.
    """
    budget=reserve_finish_watchdog_ms(
        program,qualified_through_off_upper_s=qualified_through_off_upper_s,
        installed_firmware_max_ms=installed_firmware_max_ms)
    return (budget is not None and isinstance(program,FinishProgram)
            and budget/1000.>program.endpoint_hold_s+1.)


__all__=["reserve_finish_watchdog_ms", "finish_watchdog_covers_endpoint_hold"]
