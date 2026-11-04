"""
database.py РІР‚вЂќ Р В°РЎРѓР С‘Р Р…РЎвЂ¦РЎР‚Р С•Р Р…Р Р…Р С•Р Вµ РЎвЂ¦РЎР‚Р В°Р Р…Р ВµР Р…Р С‘Р Вµ Р С‘РЎРѓРЎвЂљР С•РЎР‚Р С‘Р С‘ РЎРѓР ВµР Р…РЎРѓР С•РЎР‚Р С•Р Р† Р С‘ РЎРѓР ВµРЎРѓРЎРѓР С‘Р в„– Р В·Р В°РЎР‚РЎРЏР Т‘Р В°.
"""
import logging
import asyncio
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import aiosqlite

logger = logging.getLogger("rd6018")

DB_PATH = "rd6018.db"

_db: Optional[aiosqlite.Connection] = None
# ManagedChargeController uses this as a production/runtime gate for diagnostic trace
# persistence. Unit tests that instantiate a controller without init_db() remain
# side-effect free.
TRACE_CAPTURE_READY = False
CHARGE_EVENT_WRITE_LOCK = asyncio.Lock()


def _safe_float(value: Optional[float]) -> float:
    """Р вЂР ВµР В·Р С•Р С—Р В°РЎРѓР Р…Р С• Р С—РЎР‚Р ВµР С•Р В±РЎР‚Р В°Р В·Р С•Р Р†Р В°РЎвЂљРЎРЉ Р В·Р Р…Р В°РЎвЂЎР ВµР Р…Р С‘Р Вµ Р Р† float, Р Р†Р С•Р В·Р Р†РЎР‚Р В°РЎвЂ°Р В°РЎРЏ 0.0 Р С—РЎР‚Р С‘ Р С•РЎв‚¬Р С‘Р В±Р С”Р Вµ Р С‘Р В»Р С‘ None."""
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


async def get_db() -> aiosqlite.Connection:
    """Р СџР С•Р В»РЎС“РЎвЂЎР С‘РЎвЂљРЎРЉ persistent РЎРѓР С•Р ВµР Т‘Р С‘Р Р…Р ВµР Р…Р С‘Р Вµ РЎРѓ Р вЂР вЂќ (Р С—Р ВµРЎР‚Р ВµР С‘РЎРѓР С—Р С•Р В»РЎРЉР В·РЎС“Р ВµР СР С•Р Вµ Р СР ВµР В¶Р Т‘РЎС“ Р Р†РЎвЂ№Р В·Р С•Р Р†Р В°Р СР С‘)."""
    global _db
    if _db is None:
        _db = await aiosqlite.connect(DB_PATH)
        _db.row_factory = aiosqlite.Row
    return _db


async def close_db() -> None:
    """Р вЂ”Р В°Р С”РЎР‚РЎвЂ№РЎвЂљРЎРЉ persistent РЎРѓР С•Р ВµР Т‘Р С‘Р Р…Р ВµР Р…Р С‘Р Вµ Р С—РЎР‚Р С‘ shutdown Р В±Р С•РЎвЂљР В°."""
    global _db, TRACE_CAPTURE_READY
    if _db is not None:
        try:
            await _db.close()
        except Exception:
            pass
        _db = None
    TRACE_CAPTURE_READY = False


async def init_db() -> None:
    """Р РЋР С•Р В·Р Т‘Р В°Р Р…Р С‘Р Вµ РЎвЂљР В°Р В±Р В»Р С‘РЎвЂ  Р С—РЎР‚Р С‘ РЎРѓРЎвЂљР В°РЎР‚РЎвЂљР Вµ."""
    global TRACE_CAPTURE_READY
    db = await get_db()
    await db.execute("""
        CREATE TABLE IF NOT EXISTS sensor_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            voltage REAL,
            current REAL,
            power REAL,
            temp_ext REAL
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS charge_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_type TEXT NOT NULL,
            ah_capacity INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            current_stage TEXT,
            status TEXT DEFAULT 'active'
        )
    """)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS charge_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            message_text TEXT
        )
    """)
    from unified_charge_journal import init_journal
    await init_journal(db)
    await db.commit()
    TRACE_CAPTURE_READY = True
    logger.info("Database initialized: %s", DB_PATH)


async def cleanup_old_records() -> None:
    """Р С›РЎвЂЎР С‘РЎРѓРЎвЂљР С”Р В° Р В·Р В°Р С—Р С‘РЎРѓР ВµР в„– РЎРѓРЎвЂљР В°РЎР‚РЎв‚¬Р Вµ 30 Р Т‘Р Р…Р ВµР в„– (Р СР ВµРЎРѓРЎРЏРЎвЂ ) Р Т‘Р В»РЎРЏ РЎРЊР С”Р С•Р Р…Р С•Р СР С‘Р С‘ Р СР ВµРЎРѓРЎвЂљР В° Р Р…Р В° РЎРѓР ВµРЎР‚Р Р†Р ВµРЎР‚Р Вµ. Р РЋРЎР‚Р В°Р Р†Р Р…Р ВµР Р…Р С‘Р Вµ Р С—Р С• UTC."""
    try:
        db = await get_db()
        cutoff_time = datetime.now(timezone.utc) - timedelta(days=30)
        cutoff_iso = cutoff_time.strftime("%Y-%m-%dT%H:%M:%S") + "Z"

        await db.execute("DELETE FROM sensor_history WHERE timestamp < ?", (cutoff_iso,))
        await db.execute("DELETE FROM charge_log WHERE timestamp < ?", (cutoff_iso,))

        # Р С›РЎРѓРЎвЂљР В°Р Р†Р В»РЎРЏР ВµР С РЎвЂљР С•Р В»РЎРЉР С”Р С• Р С—Р С•РЎРѓР В»Р ВµР Т‘Р Р…Р С‘Р Вµ 100 Р В·Р В°Р Р†Р ВµРЎР‚РЎв‚¬Р ВµР Р…Р Р…РЎвЂ№РЎвЂ¦ РЎРѓР ВµРЎРѓРЎРѓР С‘Р в„–
        await db.execute("""
            DELETE FROM charge_sessions
            WHERE id NOT IN (
                SELECT id FROM charge_sessions
                ORDER BY id DESC LIMIT 100
            )
        """)

        await db.commit()
        logger.info("Database cleanup completed")
    except Exception as ex:
        logger.error("Database cleanup failed: %s", ex)


def _utc_iso() -> str:
    """Р СћР ВµР С”РЎС“РЎвЂ°Р ВµР Вµ Р Р†РЎР‚Р ВµР СРЎРЏ Р Р† UTC Р Р† РЎвЂћР С•РЎР‚Р СР В°РЎвЂљР Вµ ISO РЎРѓ РЎРѓРЎС“РЎвЂћРЎвЂћР С‘Р С”РЎРѓР С•Р С Z (Р Т‘Р В»РЎРЏ Р С–РЎР‚Р В°РЎвЂћР С‘Р С”Р В° Р Р† Р С—Р С•Р В»РЎРЉР В·Р С•Р Р†Р В°РЎвЂљР ВµР В»РЎРЉРЎРѓР С”Р С•Р С РЎвЂЎР В°РЎРѓР С•Р Р†Р С•Р С Р С—Р С•РЎРЏРЎРѓР Вµ)."""
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S") + "Z"


async def add_record(v: float, i: float, p: float, t: float, *, context: dict | None = None,
                     session_id: str | None = None) -> None:
    """Р вЂќР С•Р В±Р В°Р Р†Р С‘РЎвЂљРЎРЉ Р В·Р В°Р С—Р С‘РЎРѓРЎРЉ Р Р† sensor_history (timestamp Р Р† UTC)."""
    async with CHARGE_EVENT_WRITE_LOCK:
        try:
            db = await get_db()
            from unified_charge_journal import append_journal, append_observed_changes, resolve_observed_session
            observed = datetime.now(timezone.utc)
            timestamp = observed.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
            await db.execute(
                "INSERT INTO sensor_history (timestamp, voltage, current, power, temp_ext) VALUES (?, ?, ?, ?, ?)",
                (timestamp, v, i, p, t),
            )
            allowed = {"output_voltage_v", "set_voltage_v", "set_current_a",
                       "battery_voltage_v", "output_on", "is_cc", "is_cv",
                       "mode_source", "control_owner", "stage", "ah",
                       "ovp_triggered", "ocp_triggered", "temp_internal_c",
                       "input_voltage_v", "source_age_s", "source_evidence"}
            if context is not None and (not isinstance(context, dict) or set(context) - allowed):
                raise ValueError("unsupported telemetry journal context")
            payload = {"voltage_v": v, "current_a": i, "power_w": p,
                       "temp_ext_c": t, "mode": "unattributed"}
            if context:
                payload.update(context)
            session_id, opened, closed = await resolve_observed_session(
                db, payload=payload, explicit_session_id=session_id)
            if opened or closed:
                await append_journal(
                    db, category="lifecycle", source="telemetry_observed_epoch",
                    event="observed_session_opened" if opened else "observed_session_closed",
                    observed_at_s=observed.timestamp(), session_id=session_id,
                    payload={"observed_only": True,
                             "actual_start_or_stop_time_unknown": True,
                             "owner": payload.get("control_owner")},
                )
            await append_observed_changes(db, current=payload, observed_at_s=observed.timestamp(),
                                          session_id=session_id)
            await append_journal(db, category="measurement", source="sensor_history",
                                 event="telemetry_sample", observed_at_s=observed.timestamp(),
                                 session_id=session_id, payload=payload)
            await db.commit()
        except Exception as ex:
            if _db is not None:
                await _db.rollback()
            logger.error("add_record failed: %s", ex)


async def record_operational_event(*, category: str, source: str, event: str,
                                   payload: dict, session_id: str | None = None,
                                   observed_at_s: float | None = None) -> bool:
    """Best-effort post-event evidence, never an authorization or OFF gate.

    Writes only after DB startup; a storage failure is logged and cannot undo
    already completed physical actions. Must not be used for pre-action authority.
    """
    if not TRACE_CAPTURE_READY:
        return False
    async with CHARGE_EVENT_WRITE_LOCK:
        try:
            from unified_charge_journal import append_journal
            db = await get_db()
            await append_journal(db, category=category, source=source, event=event,
                                 payload=payload, session_id=session_id,
                                 observed_at_s=observed_at_s)
            await db.commit()
            return True
        except Exception as exc:
            if _db is not None:
                await _db.rollback()
            logger.error("unified operational journal failed (%s/%s): %s", source, event, exc)
            return False


async def get_history(
    limit: int = 100,
    since_timestamp: Optional[float] = None,
) -> Tuple[List[str], List[float], List[float]]:
    """
    Р СџР С•Р В»РЎС“РЎвЂЎР С‘РЎвЂљРЎРЉ Р Т‘Р В°Р Р…Р Р…РЎвЂ№Р Вµ Р Т‘Р В»РЎРЏ Р С–РЎР‚Р В°РЎвЂћР С‘Р С”Р В°.
    Р вЂ™Р С•Р В·Р Р†РЎР‚Р В°РЎвЂ°Р В°Р ВµРЎвЂљ (times, voltages, currents), downsampled Р Т‘Р С• limit РЎвЂљР С•РЎвЂЎР ВµР С”.
    Р вЂўРЎРѓР В»Р С‘ since_timestamp Р В·Р В°Р Т‘Р В°Р Р… (unix time) РІР‚вЂќ РЎвЂљР С•Р В»РЎРЉР С”Р С• Р В·Р В°Р С—Р С‘РЎРѓР С‘ РЎРѓ timestamp >= РЎРЊРЎвЂљР С•Р С–Р С• Р СР С•Р СР ВµР Р…РЎвЂљР В° (РЎвЂљР ВµР С”РЎС“РЎвЂ°Р В°РЎРЏ РЎРѓР ВµРЎРѓРЎРѓР С‘РЎРЏ Р В·Р В°РЎР‚РЎРЏР Т‘Р В°).
    """
    times: List[str] = []
    voltages: List[float] = []
    currents: List[float] = []

    try:
        since_iso: Optional[str] = None
        if since_timestamp and since_timestamp > 0:
            since_iso = datetime.utcfromtimestamp(since_timestamp).strftime("%Y-%m-%dT%H:%M:%S") + "Z"

        db = await get_db()
        if since_iso:
            # Р РЋР ВµРЎРѓРЎРѓР С‘РЎРЏ Р В·Р В°РЎР‚РЎРЏР Т‘Р В°: Р В±Р ВµРЎР‚РЎвЂР С Р Р†РЎРѓР Вµ РЎвЂљР С•РЎвЂЎР С”Р С‘ Р С•РЎвЂљ Р Р…Р В°РЎвЂЎР В°Р В»Р В° Р Т‘Р С• Р С”Р С•Р Р…РЎвЂ Р В° (Р Т‘Р С• ~24РЎвЂЎ Р С—РЎР‚Р С‘ Р В·Р В°Р СР ВµРЎР‚Р Вµ Р С”Р В°Р В¶Р Т‘РЎвЂ№Р Вµ 30 РЎРѓ)
            session_limit = min(limit * 50, 3000)
            async with db.execute(
                """SELECT timestamp, voltage, current FROM sensor_history
                   WHERE timestamp >= ? ORDER BY id ASC LIMIT ?""",
                (since_iso, session_limit),
            ) as cursor:
                rows = await cursor.fetchall()
        else:
            async with db.execute(
                "SELECT timestamp, voltage, current FROM sensor_history ORDER BY id DESC LIMIT ?",
                (limit * 3,),
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return times, voltages, currents

        # Р СџРЎР‚Р С‘ since_iso РЎС“Р В¶Р Вµ ASC (Р С•РЎвЂљ Р Р…Р В°РЎвЂЎР В°Р В»Р В° РЎРѓР ВµРЎРѓРЎРѓР С‘Р С‘); Р С‘Р Р…Р В°РЎвЂЎР Вµ DESC РІР‚вЂќ РЎР‚Р ВµР Р†Р ВµРЎР‚РЎРѓ Р Т‘Р В»РЎРЏ Р Р†Р С•Р В·РЎР‚Р В°РЎРѓРЎвЂљР В°Р Р…Р С‘РЎРЏ Р Р†РЎР‚Р ВµР СР ВµР Р…Р С‘
        if not since_iso:
            rows = list(reversed(rows))

        # Р СџРЎР‚Р ВµР С•Р В±РЎР‚Р В°Р В·Р С•Р Р†Р В°Р Р…Р С‘Р Вµ Р С‘ type safety
        raw_times: List[str] = []
        raw_v: List[float] = []
        raw_i: List[float] = []
        for r in rows:
            ts = r["timestamp"]
            raw_times.append(ts if ts else "")
            raw_v.append(_safe_float(r["voltage"]))
            raw_i.append(_safe_float(r["current"]))

        # Downsample Р Т‘Р С• limit РЎвЂљР С•РЎвЂЎР ВµР С”
        n = len(raw_times)
        if n <= limit:
            times, voltages, currents = raw_times, raw_v, raw_i
        else:
            step = n / limit
            for idx in range(limit):
                i = int(idx * step)
                if i >= n:
                    break
                times.append(raw_times[i])
                voltages.append(raw_v[i])
                currents.append(raw_i[i])

        return times, voltages, currents
    except Exception as ex:
        logger.error("get_history failed: %s", ex)
        return times, voltages, currents


async def add_charge_log(message: str) -> None:
    """Р вЂќР С•Р В±Р В°Р Р†Р С‘РЎвЂљРЎРЉ Р В·Р В°Р С—Р С‘РЎРѓРЎРЉ Р Р† charge_log."""
    async with CHARGE_EVENT_WRITE_LOCK:
        try:
            db = await get_db()
            from unified_charge_journal import append_journal
            observed = datetime.now(timezone.utc)
            await db.execute(
                "INSERT INTO charge_log (timestamp, message_text) VALUES (?, ?)",
                (observed.strftime("%Y-%m-%dT%H:%M:%S") + "Z", message),
            )
            # Legacy free-form messages may contain sensitive material. Record only
            # the existence and source, never duplicate untrusted arbitrary text.
            await append_journal(db, category="operator", source="charge_log",
                                 event="legacy_log_entry", observed_at_s=observed.timestamp(),
                                 payload={"message_present": bool(message)})
            await db.commit()
        except Exception as ex:
            if _db is not None:
                await _db.rollback()
            logger.error("add_charge_log failed: %s", ex)


async def get_graph_data(
    limit: int = 100,
    since_timestamp: Optional[float] = None,
) -> Tuple[List[str], List[float], List[float]]:
    """Р вЂќР В°Р Р…Р Р…РЎвЂ№Р Вµ Р Т‘Р В»РЎРЏ Р С–РЎР‚Р В°РЎвЂћР С‘Р С”Р В°. Р СџРЎР‚Р С‘ Р В°Р С”РЎвЂљР С‘Р Р†Р Р…Р С•Р С Р В·Р В°РЎР‚РЎРЏР Т‘Р Вµ Р С—Р ВµРЎР‚Р ВµР Т‘Р В°Р в„–РЎвЂљР Вµ since_timestamp=total_start_time, РЎвЂЎРЎвЂљР С•Р В±РЎвЂ№ Р С–РЎР‚Р В°РЎвЂћР С‘Р С” РЎвЂљР С•Р В»РЎРЉР С”Р С• Р С—Р С• РЎвЂљР ВµР С”РЎС“РЎвЂ°Р ВµР в„– РЎРѓР ВµРЎРѓРЎРѓР С‘Р С‘."""
    return await get_history(limit=limit, since_timestamp=since_timestamp)


async def get_graph_data_with_temp(
    limit: int = 100,
    since_timestamp: Optional[float] = None,
) -> Tuple[List[str], List[float], List[float], List[float]]:
    """
    Р вЂќР В°Р Р…Р Р…РЎвЂ№Р Вµ Р Т‘Р В»РЎРЏ Р С–РЎР‚Р В°РЎвЂћР С‘Р С”Р В° РЎРѓ РЎвЂљР ВµР СР С—Р ВµРЎР‚Р В°РЎвЂљРЎС“РЎР‚Р С•Р в„–.
    Р вЂ™Р С•Р В·Р Р†РЎР‚Р В°РЎвЂ°Р В°Р ВµРЎвЂљ (times, voltages, currents, temps).
    """
    times: List[str] = []
    voltages: List[float] = []
    currents: List[float] = []
    temps: List[float] = []

    try:
        since_iso: Optional[str] = None
        if since_timestamp and since_timestamp > 0:
            since_iso = datetime.utcfromtimestamp(since_timestamp).strftime("%Y-%m-%dT%H:%M:%S") + "Z"

        db = await get_db()
        if since_iso:
            # Prefer recent samples when a long interval exceeds the fetch cap.
            # Fetching oldest-first used to freeze the 24h graph's right edge once
            # the window contained more than 3000 raw measurements.
            session_limit = max(1, min(limit * 50, 25000))
            async with db.execute(
                """SELECT timestamp, voltage, current, temp_ext FROM sensor_history
                   WHERE timestamp >= ? ORDER BY id DESC LIMIT ?""",
                (since_iso, session_limit),
            ) as cursor:
                rows = list(reversed(await cursor.fetchall()))
        else:
            async with db.execute(
                "SELECT timestamp, voltage, current, temp_ext FROM sensor_history ORDER BY id DESC LIMIT ?",
                (limit * 3,),
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return times, voltages, currents, temps

        if not since_iso:
            rows = list(reversed(rows))

        raw_times: List[str] = []
        raw_v: List[float] = []
        raw_i: List[float] = []
        raw_t: List[float] = []
        for r in rows:
            ts = r["timestamp"]
            raw_times.append(ts if ts else "")
            raw_v.append(_safe_float(r["voltage"]))
            raw_i.append(_safe_float(r["current"]))
            raw_t.append(_safe_float(r["temp_ext"]))

        n = len(raw_times)
        if n <= limit:
            times, voltages, currents, temps = raw_times, raw_v, raw_i, raw_t
        else:
            # Preserve both ends of the visible history. The old n/limit
            # stride omitted the latest sample, delaying graph freshness
            # and cache-key changes on long (e.g. 24h) windows.
            for idx in range(limit):
                i = n - 1 if limit == 1 else round(idx * (n - 1) / (limit - 1))
                times.append(raw_times[i])
                voltages.append(raw_v[i])
                currents.append(raw_i[i])
                temps.append(raw_t[i])

        return times, voltages, currents, temps
    except Exception as ex:
        logger.error("get_graph_data_with_temp failed: %s", ex)
        return times, voltages, currents, temps


async def get_logs_data(limit: int = 5) -> Tuple[List[str], List[float], List[float], List[float]]:
    """
    Р СџР С•Р В»РЎС“РЎвЂЎР С‘РЎвЂљРЎРЉ Р С—Р С•РЎРѓР В»Р ВµР Т‘Р Р…Р С‘Р Вµ Р В·Р В°Р С—Р С‘РЎРѓР С‘ Р Т‘Р В»РЎРЏ Р Р†РЎвЂ№Р Р†Р С•Р Т‘Р В° Р В»Р С•Р С–Р С•Р Р† (РЎРѓ temp_ext).
    Р вЂ™Р С•Р В·Р Р†РЎР‚Р В°РЎвЂ°Р В°Р ВµРЎвЂљ (times, voltages, currents, temps) Р Р† РЎвЂ¦РЎР‚Р С•Р Р…Р С•Р В»Р С•Р С–Р С‘РЎвЂЎР ВµРЎРѓР С”Р С•Р С Р С—Р С•РЎР‚РЎРЏР Т‘Р С”Р Вµ (Р С•РЎвЂљ РЎРѓРЎвЂљР В°РЎР‚Р С•Р С–Р С• Р С” Р Р…Р С•Р Р†Р С•Р СРЎС“).
    """
    times: List[str] = []
    voltages: List[float] = []
    currents: List[float] = []
    temps: List[float] = []

    try:
        db = await get_db()
        async with db.execute(
            "SELECT timestamp, voltage, current, temp_ext FROM sensor_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()

        if not rows:
            return times, voltages, currents, temps

        rows = list(reversed(rows))
        for r in rows:
            ts = r["timestamp"] if r["timestamp"] else ""
            times.append(ts)
            voltages.append(_safe_float(r["voltage"]))
            currents.append(_safe_float(r["current"]))
            temps.append(_safe_float(r["temp_ext"]))

        return times, voltages, currents, temps
    except Exception as ex:
        logger.error("get_logs_data failed: %s", ex)
        return times, voltages, currents, temps


async def get_raw_history(
    limit: int = 50,
    max_minutes: int = 180,
) -> Tuple[List[str], List[float], List[float]]:
    """
    Р СџР С•Р В»РЎС“РЎвЂЎР С‘РЎвЂљРЎРЉ Р С—Р С•РЎРѓР В»Р ВµР Т‘Р Р…Р С‘Р Вµ limit Р В·Р В°Р С—Р С‘РЎРѓР ВµР в„– Р В±Р ВµР В· Р Т‘Р В°РЎС“Р Р…РЎРѓР ВµР СР С—Р В»Р С‘Р Р…Р С–Р В°.
    Р СћР С•Р В»РЎРЉР С”Р С• Р В·Р В° Р С—Р С•РЎРѓР В»Р ВµР Т‘Р Р…Р С‘Р Вµ max_minutes Р СР С‘Р Р…РЎС“РЎвЂљ (РЎвЂЎРЎвЂљР С•Р В±РЎвЂ№ Р Р…Р Вµ РЎРѓР СР ВµРЎв‚¬Р С‘Р Р†Р В°РЎвЂљРЎРЉ РЎР‚Р В°Р В·Р Р…РЎвЂ№Р Вµ РЎРѓР ВµРЎРѓРЎРѓР С‘Р С‘ Р В·Р В°РЎР‚РЎРЏР Т‘Р В°).
    Р вЂ™Р С•Р В·Р Р†РЎР‚Р В°РЎвЂ°Р В°Р ВµРЎвЂљ (times, voltages, currents) Р Р† РЎвЂ¦РЎР‚Р С•Р Р…Р С•Р В»Р С•Р С–Р С‘РЎвЂЎР ВµРЎРѓР С”Р С•Р С Р С—Р С•РЎР‚РЎРЏР Т‘Р С”Р Вµ (Р С•РЎвЂљ РЎРѓРЎвЂљР В°РЎР‚Р С•Р С–Р С• Р С” Р Р…Р С•Р Р†Р С•Р СРЎС“).
    """
    times: List[str] = []
    voltages: List[float] = []
    currents: List[float] = []

    try:
        since = (datetime.utcnow() - timedelta(minutes=max_minutes)).strftime("%Y-%m-%dT%H:%M:%S") + "Z"
        db = await get_db()
        async with db.execute(
            """SELECT timestamp, voltage, current FROM sensor_history
               WHERE timestamp >= ? ORDER BY id DESC LIMIT ?""",
            (since, limit),
        ) as cursor:
            rows = await cursor.fetchall()

        if not rows:
            return times, voltages, currents

        rows = list(reversed(rows))
        for r in rows:
            ts = r["timestamp"] if r["timestamp"] else ""
            times.append(ts)
            voltages.append(_safe_float(r["voltage"]))
            currents.append(_safe_float(r["current"]))

        return times, voltages, currents
    except Exception as ex:
        logger.error("get_raw_history failed: %s", ex)
        return times, voltages, currents
