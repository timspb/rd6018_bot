"""Read-only evidence from the ordinary verified OFF transaction.

No extra physical read, OFF command or modification of Safety verification.
The existing transport checks actual client/transport identity and post-
receipt R18/U/I callbacks. Failure here cannot change the OFF result.
"""
from __future__ import annotations
from dataclasses import dataclass
import time
from typing import Mapping
from runtime.output.command_receipt import OutputCommandReceipt
from application.start_transaction_validation import native_off_timestamp_after_receipt


@dataclass(frozen=True)
class VerifiedOffObservation:
    receipt: OutputCommandReceipt
    native_report: tuple
    request_started_monotonic: float
    observed_monotonic: float


def project_verified_off(owner, observation, started):
    receipt=observation.receipt
    if not isinstance(receipt,OutputCommandReceipt) or receipt.requested_target is not False:
        return None
    reader=getattr(owner,"get_post_on_native_phase",None)
    if not callable(reader):
        return None
    sample=reader(receipt)
    if not isinstance(sample,Mapping) or sample.get("status")!="OBSERVED":
        return None
    if (sample.get("source_transport") is not observation.source_transport
            or sample.get("source_client") is not observation.source_client
            or observation.source_client is None
            or sample.get("connection_generation")!=receipt.connection_generation):
        return None
    records=sample["records"]
    r18=records["output_r18"]
    if any(type(records[k]["value"]) not in (int,float) or records[k]["value"]!=0
           for k in ("voltage_v","current_a")):
        return None
    report=(r18["value"],{
        "source":r18["source"],"source_key":"output_state_code_v2",
        "status":"ok","native_type":r18["native_type"],"key":r18["key"],
        "device_id":r18["device_id"],"connection_generation":r18["connection_generation"],
        "subscription_timestamp_monotonic":r18["subscription_timestamp_monotonic"],
    })
    timestamp=native_off_timestamp_after_receipt(report,
        receipt_completed_monotonic=receipt.terminal_completed_monotonic,
        connection_generation=receipt.connection_generation)
    observed=time.monotonic()
    if (timestamp is None or not started<=receipt.terminal_completed_monotonic<timestamp<=observed):
        return None
    return VerifiedOffObservation(receipt,report,started,observed)
