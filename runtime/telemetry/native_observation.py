"""Shared read-only callback provenance qualification, no transport calls."""
from __future__ import annotations


def qualify_native_fields(live, *, fields, now_monotonic):
    from collections.abc import Mapping
    from rd6018_telemetry import (
        finite_float, DEFAULT_CRITICAL_MAX_AGE_S, DEFAULT_CRITICAL_MAX_SKEW_S,
    )
    meta = live.get("_meta")
    raw = {}
    stamps, generations, identities = [], set(), set()
    valid = True
    for key in fields:
        item = meta.get(key) if isinstance(meta, Mapping) else None
        item = item if isinstance(item, Mapping) else {}
        value = finite_float(live.get(key))
        stamp = finite_float(item.get("subscription_timestamp_monotonic"))
        generation = item.get("connection_generation")
        identity = (item.get("device_id"), item.get("key"))
        raw[key] = {"value":value, "stamp":stamp, "generation":generation,
                    "source":item.get("source"), "source_key":item.get("source_key"),
                    "status":item.get("status"), "native_type":item.get("native_type"),
                    "device_id":identity[0], "key":identity[1],
                    "last_reported":item.get("last_reported")}
        if (item.get("source") != "esp_native_api"
                or item.get("source_key") != fields[key]
                or item.get("native_type") != "SensorState"
                or item.get("status") != "ok"
                or type(generation) is not int
                or any(type(x) is not int for x in identity)
                or identity in identities
                or value is None or stamp is None
                or not 0 <= now_monotonic-stamp <= DEFAULT_CRITICAL_MAX_AGE_S):
            valid = False
            continue
        stamps.append(stamp)
        generations.add(generation)
        identities.add(identity)
    native_fresh = (valid and len(stamps)==len(fields) and len(generations)==1
                    and max(stamps)-min(stamps)<=DEFAULT_CRITICAL_MAX_SKEW_S)
    return raw, bool(native_fresh)
