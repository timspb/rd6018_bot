"""Presentation only: distinguish valid MAIN CV from a clipped/invalid tail."""
from __future__ import annotations

from typing import Any, Mapping


def main_endpoint_stage_status(snapshot: Mapping[str, Any], *,
                               stage: str, regulator: str,
                               telemetry_stale: bool) -> str | None:
    """Return a short override for an invalid MAIN endpoint, or None."""
    if (stage != "Main Charge" or telemetry_stale or regulator != "CV"
            or not isinstance(snapshot, Mapping)):
        return None
    endpoint = snapshot.get("main_endpoint")
    if not isinstance(endpoint, Mapping):
        return None
    status = endpoint.get("status")
    if status == "current_limited":
        return "MAIN CV: Iset ограничивает ток; хвост не подтверждён"
    if status == "data_invalid":
        return "MAIN CV: достоверность хвоста не установлена; требуется проверка измерений"
    return None
