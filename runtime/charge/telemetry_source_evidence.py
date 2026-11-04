"""Source-aware read-only telemetry evidence for the unified charge journal.

No command, HA request, sensor polling or physical safety decision lives here.
Unknown provenance is reported as unknown; it is never manufactured as fresh.
"""
from __future__ import annotations

from collections.abc import Mapping
from rd6018_telemetry import finite_float, telemetry_freshness

SOURCE_KEYS = (
    "output_state_code_v2", "regulation_code", "protection_code",
    "set_voltage", "set_current", "battery_voltage", "current",
)


def summarize_sources(live: Mapping, *, now_epoch_s: float | None = None) -> dict:
    metadata = live.get("_meta")
    sources: dict[str, dict] = {}
    for key in SOURCE_KEYS:
        entry = metadata.get(key) if isinstance(metadata, Mapping) else None
        if not isinstance(entry, Mapping):
            sources[key] = {"freshness": "unknown", "reason_code": "no_source_metadata"}
            continue
        # Existing canonical freshness semantics, never custom assumptions.
        result = telemetry_freshness(live, [key], now_epoch_s=now_epoch_s)
        source_key = entry.get("source_key")
        sources[key] = {
            "freshness": "fresh" if result.valid else "stale_or_invalid",
            "reason_code": "fresh" if result.valid else "freshness_rejected",
            "age_s": finite_float(result.max_age_s),
            "reported_source": str(source_key)[:80] if isinstance(source_key, str) else "not_stated",
        }
    modbus_age = finite_float(live.get("safety_modbus_age"))
    modbus = {"freshness": "unknown", "reason_code": "no_modbus_age"}
    if modbus_age is not None:
        modbus = {"freshness": "observed_age_only", "reason_code": "age_reported",
                  "age_s": modbus_age}
    return {"sources": sources, "modbus": modbus,
            "native_provenance": "not_independently_attested"}


def source_transitions(previous: Mapping | None, current: Mapping) -> list[dict]:
    """Emit only changes in source evidence; a new process gets baseline only."""
    if previous is None:
        return []
    out: list[dict] = []
    for key, latest in current["sources"].items():
        old = previous["sources"].get(key, {})
        if latest["freshness"] != old.get("freshness"):
            out.append({"source_key": key, "before": old.get("freshness", "unknown"),
                        "after": latest["freshness"], "cause": "telemetry_snapshot"})
    return out
