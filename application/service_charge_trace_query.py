"""Read-only registered-battery MAIN/DESULF/MIX trace history.

Consumes the existing 30-second recovery trace journal. It does not create
a charge completion receipt, endpoint, SOC, capacity or a second recorder.
"""
from __future__ import annotations

import sqlite3
from math import isfinite

from database import get_db


async def latest_trace_sessions_for_battery(
    battery_id: str, *, db=None, limit: int = 3
) -> list[dict]:
    """Summarize actual persisted samples, scoped BEFORE the SQL limit."""
    if not isinstance(battery_id,str) or not battery_id.strip():
        raise ValueError("selected_battery_required")
    if type(limit) is not int or not 1<=limit<=3:
        raise ValueError("bounded_trace_history_limit_required")
    conn=db or await get_db()
    try:
        cursor=await conn.execute(
            "SELECT session_id, battery_id, MIN(started_at), "
            "MAX(timestamp_s), COUNT(*), "
            "SUM(CASE WHEN output_on=1 THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN output_on=1 AND is_cv=1 THEN 1 ELSE 0 END), "
            "MAX(temp_c) "
            "FROM recovery_trace_points WHERE battery_id=? "
            "GROUP BY session_id ORDER BY MAX(timestamp_s) DESC LIMIT ?",
            (battery_id,limit))
        grouped=await cursor.fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return []
        raise

    result=[]
    for row in grouped:
        (session_id, owner, started, last_at, count, on_samples,
         cv_samples, max_temp_c) = tuple(row)
        if (owner!=battery_id or not isinstance(session_id,str)
                or not session_id
                or type(count) is not int or count<1
                or type(started) not in (int,float)
                or type(last_at) not in (int,float)
                or not isfinite(started) or not isfinite(last_at)
                or started<=0 or last_at<started):
            continue
        cursor=await conn.execute(
            "SELECT stage, voltage_v, current_a, temp_c, output_on, "
            "target_voltage_v, is_cv, is_cc "
            "FROM recovery_trace_points "
            "WHERE battery_id=? AND session_id=? "
            "ORDER BY timestamp_s DESC,id DESC LIMIT 1",
            (battery_id,session_id))
        latest=await cursor.fetchone()
        if latest is None:
            continue
        stage,voltage,current,temp,output_on,target,is_cv,is_cc=tuple(latest)
        def number(value):
            if type(value) not in (int,float) or not isfinite(value):
                return None
            return float(value)
        result.append(dict(
            battery_id=battery_id,
            started_at=float(started),
            last_observed_at_s=float(last_at),
            sample_count=count,
            last_stage=str(stage) if stage else "UNKNOWN",
            last_voltage_v=number(voltage),
            last_current_a=number(current),
            last_temp_c=number(temp),
            last_target_voltage_v=number(target),
            last_output_on=(bool(output_on) if output_on in (0,1)
                            and type(output_on) is int else None),
            on_sample_count=int(on_samples or 0),
            cv_reported_on_sample_count=int(cv_samples or 0),
            max_observed_temp_c=number(max_temp_c),
        ))
    return result


__all__=["latest_trace_sessions_for_battery"]
