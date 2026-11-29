"""Translate existing typed OFF receipt and Native callback to ledger settlement.

No hardware call, no polling, no new clock or permission owner. Invalid or
missing evidence is an unknown settlement, not zero exposure.
"""
from __future__ import annotations
import math
from application.start_transaction_validation import (
    start_off_receipt_completed_at, native_off_timestamp_after_receipt,
)
from runtime.output.command_receipt import OutputCommandReceipt
from rd6018_telemetry import DEFAULT_CRITICAL_MAX_AGE_S
from runtime.charge.strategy.recovery_budget_ledger import ElapsedBounds, OffSettlement


def settlement_from_off_receipt(*, operation_id: str, receipt, native_report,
                                request_started_monotonic: float,
                                observed_monotonic: float,
                                origin_monotonic: float,
                                elapsed: ElapsedBounds | None) -> OffSettlement:
    """Qualify physical OFF via existing START receipt predicates.

    The caller's elapsed upper bound must cover the post-receipt observation,
    not merely the command completion. This function cannot verify a clock's
    origin or containment latency, and cannot authorize another command.
    """
    def unknown():
        return OffSettlement(operation_id,None,False,"")
    try:
        if not isinstance(elapsed,ElapsedBounds):
            return unknown()
        completed=start_off_receipt_completed_at(receipt,receipt_type=OutputCommandReceipt)
        if (completed is None or not isinstance(receipt.raw_terminal_identity,str)
                or not receipt.raw_terminal_identity.strip() or receipt.connection_generation<=0):
            return unknown()
        timestamp=native_off_timestamp_after_receipt(
            native_report,receipt_completed_monotonic=completed,
            connection_generation=receipt.connection_generation)
        if timestamp is None:
            return unknown()
        meta=native_report[1]
        if (meta.get("source")!="esp_native_api" or meta.get("source_key")!="output_state_code_v2"
                or type(meta.get("key")) is not int or type(meta.get("device_id")) is not int
                or any(type(x) not in (int,float) or not math.isfinite(x)
                       for x in (request_started_monotonic,observed_monotonic,origin_monotonic))
                or not 0<=origin_monotonic<=request_started_monotonic<=completed<timestamp<=observed_monotonic
                or not elapsed.lower_s<=observed_monotonic-origin_monotonic<=elapsed.upper_s
                or observed_monotonic-timestamp>DEFAULT_CRITICAL_MAX_AGE_S):
            return unknown()
        return OffSettlement(operation_id,elapsed,True,
            f"native-off:{receipt.request_id}:generation={receipt.connection_generation}:callback={timestamp}",
            receipt_key=f"{receipt.connection_generation}:{receipt.request_id}",
            request_started_elapsed_s=request_started_monotonic-origin_monotonic)
    except (AttributeError,TypeError,ValueError,OverflowError):
        return unknown()


async def record_budget_off(identity, expected_revision, *, operation_id, receipt, native_report,
                            request_started_monotonic, observed_monotonic,
                            origin_monotonic, elapsed):
    """Persist an observed settlement; caller remains the sole execution owner.

    Deliberately no OFF command, extra read, retry or authorization. A crash
    before the durable write leaves a pending reservation. Unknown evidence
    persists as an invalid ledger through the same revision transaction.
    """
    from application.recovery_budget_store import settle_budget
    settlement=settlement_from_off_receipt(
        operation_id=operation_id,receipt=receipt,native_report=native_report,
        request_started_monotonic=request_started_monotonic,
        observed_monotonic=observed_monotonic,origin_monotonic=origin_monotonic,
        elapsed=elapsed)
    return await settle_budget(identity,expected_revision,settlement)
