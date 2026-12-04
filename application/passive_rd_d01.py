"""Operator-requested D01: original HASS Native read + existing battery DB.

Never issues START, OFF, ON, SET, watchdog or additional telemetry polling.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import monotonic,time

from application.operator_read_source import OperatorReadSource
from battery_registry import get_battery,latest_service_review
from battery_diagnostics_d01_store import (
    latest_passive_rd_d01,append_passive_rd_d01)
from runtime.charge.evidence.passive_rd_d01 import (
    PassiveRdD01,PassiveRdD01Comparison,
    qualify_passive_rd_d01,compare_passive_rd_d01)


@dataclass(frozen=True)
class OperatorD01Result:
    status:str
    battery_id:str
    sample:PassiveRdD01|None=None
    comparison:PassiveRdD01Comparison|None=None
    source_record_id:int|None=None
    independent_review:str="UNKNOWN"


async def observe_operator_passive_d01(
        app,battery_id:str, *,
        now_monotonic:float|None=None,
        measured_at_s:float|None=None,
        source:OperatorReadSource|None=None)->OperatorD01Result:
    if not isinstance(battery_id,str) or not battery_id.strip():
        return OperatorD01Result("NO_SELECTED_BATTERY",str(battery_id))
    registered=await get_battery(battery_id)
    if registered is None:
        return OperatorD01Result("BATTERY_NOT_REGISTERED",battery_id)
    owner=source or OperatorReadSource(app)
    live=await owner.read_live()
    now=float(now_monotonic if now_monotonic is not None else monotonic())
    measured_at=float(measured_at_s if measured_at_s is not None else time())
    sample=qualify_passive_rd_d01(
        live,battery_id=battery_id,
        registry_snapshot=registered.registry_snapshot,
        battery_instance_id=registered.instance_id,
        now_monotonic=now,measured_at_s=measured_at)
    if sample is None:
        return OperatorD01Result(
            "NATIVE_OFF_OR_FRESH_U_I_T_UNQUALIFIED",battery_id)
    previous=await latest_passive_rd_d01(battery_id)
    comparison=compare_passive_rd_d01(previous,sample)
    row,created=await append_passive_rd_d01(sample)
    if not created:
        # Even two concurrent Telegram clicks can only persist one source
        # reading. The report still exposes the original row, not a new
        # artificial relaxation or charge-retention interval.
        return OperatorD01Result(
            "REUSED_NATIVE_SAMPLE",battery_id,sample,
            compare_passive_rd_d01(previous,sample),row)
    review=await latest_service_review(battery_id)
    independent="UNKNOWN"
    if review is not None and review.current is True:
        evidence=review.evidence
        if evidence.dangerous_defect is True:
            independent="DOCUMENTED_DANGEROUS_DEFECT"
        elif evidence.ordinary_charge_needed is True:
            independent="DOCUMENTED_ORDINARY_CHARGE_NEEDED"
        elif evidence.function.value=="adequate":
            independent="FUNCTION_ADEQUATE_BY_SEPARATE_REVIEW"
    return OperatorD01Result(
        "MEASURED_RD_OUTPUT_OFF",battery_id,sample,comparison,
        row,independent)


__all__=["OperatorD01Result","observe_operator_passive_d01"]
