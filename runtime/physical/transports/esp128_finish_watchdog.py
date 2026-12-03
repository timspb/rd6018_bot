"""Original ESPDirect Native connector: correlated FINISH edge watchdog actions.

No second physical writer: actions are sent only by a higher-level original
ExecutionPort transaction. Ordinary managed safety lease stays untouched.
Service dispatch is NOT evidence; fresh post-action Native callback cohorts
with matching request IDs and monotonic generation are required.
"""
from __future__ import annotations

import asyncio
import inspect
import math
import time
from collections.abc import Mapping
from typing import Any

_FIELDS={
    "armed":("finish_watchdog_armed","BinarySensorInfo","BinarySensorState"),
    "tripped":("finish_watchdog_tripped","BinarySensorInfo","BinarySensorState"),
    "generation":("finish_watchdog_generation","SensorInfo","SensorState"),
    "remaining_s":("finish_watchdog_remaining","SensorInfo","SensorState"),
    "request_id":("finish_watchdog_request","TextSensorInfo","TextSensorState"),
}
_MAX_NATIVE_AGE_S=5.0
_ACK_TIMEOUT_S=5.0


def _resolve_entity(transport,object_id,expected):
    # Exact firmware object_id only, never prefix/substring searches that can
    # accidentally bind an unrelated sensor with a similar readable name.
    matches=[e for e in transport.entities
             if str(getattr(e,"object_id",""))==object_id
             and type(e).__name__==expected]
    return matches[0] if len(matches)==1 else None


async def read_finish_watchdog_native(transport)->dict[str,Any]|None:
    await transport._ensure_state_subscription()
    if getattr(transport,"_reconnecting_subscription",True):
        return None
    connection=transport._native_connection_generation
    values={}
    stamps=[]
    callback_times={}
    for field,(oid,info_type,state_type) in _FIELDS.items():
        entity=_resolve_entity(transport,oid,info_type)
        if entity is None:
            return None
        value,meta=transport._read_subscribed_state(oid,info_type)
        if (meta.get("source")!="esp_native_api"
                or meta.get("status")!="ok"
                or meta.get("native_type")!=state_type
                or meta.get("connection_generation")!=connection
                or type(meta.get("age_s")) not in (int,float)
                or not math.isfinite(meta["age_s"])
                or meta["age_s"]<0
                # Request ID is a latched identity, published only on ARM
                # and explicit recovery. Its callback may be old within the
                # SAME connection; freshness applies to armed/tripped/
                # generation/remaining, not to an unchanged identity.
                or (field!="request_id"
                    and meta["age_s"]>_MAX_NATIVE_AGE_S)
                or type(meta.get("subscription_timestamp_monotonic"))
                   not in (int,float)):
            return None
        stamp=float(meta["subscription_timestamp_monotonic"])
        if not math.isfinite(stamp):
            return None
        if field!="request_id":
            stamps.append(stamp)
        callback_times[field]=stamp
        values[field]=value
    if (max(stamps)-min(stamps)>_MAX_NATIVE_AGE_S
            or type(values["armed"]) is not bool
            or type(values["tripped"]) is not bool
            or type(values["request_id"]) is not str
            or type(values["generation"]) not in (int,float)
            or not math.isfinite(values["generation"])
            or values["generation"]<0
            or int(values["generation"])!=values["generation"]
            or type(values["remaining_s"]) not in (int,float)
            or not math.isfinite(values["remaining_s"])
            or values["remaining_s"]<0):
        return None
    return {**values,"generation":int(values["generation"]),
            "connection_generation":connection,
            "callback_times":callback_times,
            "source":"esp_native_api"}


async def execute_finish_watchdog_action(
    transport,*,action:str,request_id:str,budget_ms:int|None=None,
)->dict[str,Any]|None:
    """One action/one response; no resend after reconnect or timeout."""
    from aioesphomeapi.model import UserServiceArgType
    if (action not in ("arm","clear","recover")
            or type(request_id) is not str or not 1<=len(request_id)<=48
            or any(not (ch.isascii() and (ch.isalnum() or ch in "_-"))
                   for ch in request_id)
            or (action=="arm" and
                (type(budget_ms) is not int or not 10000<=budget_ms<=7200000))
            or (action!="arm" and budget_ms is not None)
            or (action=="recover" and not request_id.startswith("recovery-"))):
        raise ValueError("finish_watchdog_action_invalid")
    prior=await read_finish_watchdog_native(transport)
    if (prior is None
            or (action!="recover" and prior["tripped"])
            or (action=="recover" and
                (not prior["tripped"] or prior["armed"]))
            or (action=="arm" and prior["armed"])
            or (action=="clear" and (
                not prior["armed"] or prior["request_id"]!=request_id))):
        return None
    client=transport.client
    connection=transport._native_connection_generation
    name="rd6018_finish_watchdog_"+action
    matches=[service for service in transport.services
             if str(getattr(service,"name",""))==name]
    if len(matches)!=1 or client is None:
        return None
    schema={str(getattr(arg,"name","")):getattr(arg,"type",None)
            for arg in getattr(matches[0],"args",())}
    expected={"request_id":UserServiceArgType.STRING}
    if action=="arm":
        expected["budget_ms"]=UserServiceArgType.INT
    if schema!=expected:
        return None
    payload={"request_id":request_id}
    if action=="arm":
        payload["budget_ms"]=budget_ms
    submitted=time.monotonic()
    try:
        submitted_action=client.execute_service(matches[0],payload)
        if inspect.isawaitable(submitted_action):
            await submitted_action
        deadline=submitted+_ACK_TIMEOUT_S
        while time.monotonic()<deadline:
            if (transport.client is not client or
                    transport._native_connection_generation!=connection
                    or getattr(transport,"_reconnecting_subscription",False)):
                return None
            observed=await read_finish_watchdog_native(transport)
            if (observed is not None
                    and observed["connection_generation"]==connection
                    and observed["generation"]>prior["generation"]
                    # Changed generation and state must be delivered AFTER
                    # this exact service invocation, not merely be fresh.
                    and observed["callback_times"]["generation"]>submitted
                    and observed["callback_times"]["armed"]>submitted
                    and (action=="clear" or
                         observed["callback_times"]["request_id"]>submitted)
                    and observed["tripped"] is False
                    and (observed["armed"] is (action=="arm"))
                    # Even CLEAR must retain the exact ARM identity. A newer
                    # callback for another request is not our acknowledgement.
                    and observed["request_id"]==request_id
                    and ((action=="arm" and
                          0<observed["remaining_s"]<=budget_ms/1000)
                         or (action!="arm" and
                             observed["remaining_s"]==0))):
                return observed
            await asyncio.sleep(.2)
    except (OSError,RuntimeError,asyncio.TimeoutError):
        return None
    return None


__all__=["read_finish_watchdog_native","execute_finish_watchdog_action"]
