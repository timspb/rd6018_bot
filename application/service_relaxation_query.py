"""Read existing passive OFF voltage-relaxation journal for selected battery.

No recorder, timer, numeric charging policy, actuator, or new database owner.
A passive SAFE_WAIT trace is NEVER model-specific qualified capacity REST.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from math import isfinite
import sqlite3
from pathlib import Path
import aiosqlite
import database


@dataclass(frozen=True)
class LatestRelaxationSummary:
    battery_id: str
    profile: str
    status: str
    continuation: str
    sample_count: int
    observed_span_s: float
    early_slope_mv_min: float | None
    late_slope_mv_min: float | None
    qualified_capacity_rest: bool = False


def _slope(raw: object) -> float | None:
    if not isinstance(raw,dict) or raw.get("status") != "measured":
        return None
    value=raw.get("slope_mv_per_min")
    if type(value) not in (int,float) or not isfinite(value):
        return None
    return float(value)


async def latest_relaxation_by_battery(
    battery_id: str, *, db=None
) -> LatestRelaxationSummary | None:
    if not isinstance(battery_id,str) or not battery_id.strip():
        raise ValueError("selected_battery_required")
    if db is None:
        # D063 has always owned a separate read-only passive SQLite journal.
        # Never query the charger's rd6018.db or create empty tables there.
        path = Path(database.DB_PATH).resolve().with_name(
            "voltage_relaxation.db"
        )
        if path.is_symlink() or not path.is_file():
            return None
        async with aiosqlite.connect(path.as_uri() + "?mode=ro", uri=True) as read_only:
            return await latest_relaxation_by_battery(battery_id, db=read_only)
    connection=db
    try:
        cursor=await connection.execute(
            "SELECT battery_id, profile, status, continuation, "
            "started_at_s, last_at_s, signature_json, run_key, segment "
            "FROM voltage_relaxation_runs WHERE battery_id=? "
            "ORDER BY last_at_s DESC, segment DESC LIMIT 1", (battery_id,))
        latest=await cursor.fetchone()
    except sqlite3.OperationalError as exc:
        # Optional passive journal not created yet by its real recorder.
        if "no such table" in str(exc):
            return None
        raise
    if latest is None:
        return None
    (owner,profile,status,continuation,started,ended,raw,key,segment)=tuple(latest)
    if (owner!=battery_id or type(started) not in (int,float)
            or type(ended) not in (int,float)
            or not isfinite(started) or not isfinite(ended)
            or ended<started):
        return None
    try:
        signature=json.loads(raw)
    except (TypeError,ValueError):
        return None
    if not isinstance(signature,dict):
        return None
    samples=await connection.execute(
        "SELECT COUNT(*) FROM voltage_relaxation_samples "
        "WHERE run_key=? AND segment=?", (key,segment))
    count=await samples.fetchone()
    if not count or type(count[0]) is not int:
        return None
    return LatestRelaxationSummary(
        battery_id=battery_id,profile=str(profile),status=str(status),
        continuation=str(continuation),sample_count=count[0],
        observed_span_s=float(ended-started),
        early_slope_mv_min=_slope(signature.get("relax_5_15")),
        late_slope_mv_min=_slope(signature.get("relax_15_60")),
    )


__all__=["LatestRelaxationSummary","latest_relaxation_by_battery"]
