"""Canonical append-only charge evidence table in the existing SQLite database.

One ordered event stream, no second service, no implicit actuation. Payload keys
are explicit allowlists at ingestion boundaries. Historical tables remain intact.
"""
from __future__ import annotations

import json
import math
import time
from typing import Any, Mapping

TABLE = "charge_event_journal"
CATEGORIES = frozenset({"measurement", "operator", "trace", "command", "receipt", "protection", "lifecycle", "fault"})


async def init_journal(db) -> None:
    await db.execute("""
        CREATE TABLE IF NOT EXISTS charge_event_journal (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            observed_at_s REAL NOT NULL,
            recorded_at_s REAL NOT NULL,
            category TEXT NOT NULL,
            source TEXT NOT NULL,
            session_id TEXT,
            event TEXT NOT NULL,
            payload_json TEXT NOT NULL
        )
    """)
    await db.execute("CREATE INDEX IF NOT EXISTS idx_charge_event_journal_time ON charge_event_journal(observed_at_s,seq)")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_charge_event_journal_session ON charge_event_journal(session_id,seq)")
    # Evidence is immutable through ordinary SQL UPDATE/DELETE. Controlled
    # archival/migration must use an explicit, reviewed procedure instead.
    await db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_charge_event_journal_no_update
        BEFORE UPDATE ON charge_event_journal
        BEGIN SELECT RAISE(ABORT, 'charge event journal is append-only'); END
    """)
    await db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_charge_event_journal_no_delete
        BEFORE DELETE ON charge_event_journal
        BEGIN SELECT RAISE(ABORT, 'charge event journal is append-only'); END
    """)


def _json_payload(payload: Mapping[str, Any]) -> str:
    if not isinstance(payload, Mapping) or len(payload) > 64:
        raise ValueError("journal payload must be a bounded mapping")

    def validate(value: Any, *, depth: int = 0) -> None:
        if depth > 6:
            raise ValueError("journal payload too deeply nested")
        if isinstance(value, Mapping):
            if len(value) > 128:
                raise ValueError("journal payload mapping too large")
            for key, item in value.items():
                if not isinstance(key, str) or not key or len(key) > 100:
                    raise ValueError("journal payload key invalid")
                if any(word in key.lower() for word in
                       ("token", "password", "secret", "private_key", "credential")):
                    raise ValueError("credential-like journal field forbidden")
                validate(item, depth=depth + 1)
        elif isinstance(value, (list, tuple)):
            if len(value) > 128:
                raise ValueError("journal payload list too long")
            for item in value:
                validate(item, depth=depth + 1)
        elif not (value is None or isinstance(value, (str, int, float, bool))):
            raise ValueError("journal payload value type forbidden")
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError("non-finite journal value")

    validate(payload)
    encoded = json.dumps(payload, allow_nan=False, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 32768:
        raise ValueError("journal payload exceeds 32KiB")
    return encoded


async def append_journal(db, *, category: str, source: str, event: str,
                         payload: Mapping[str, Any], observed_at_s: float | None = None,
                         session_id: str | None = None) -> None:
    """Append within the caller's SQLite transaction; caller commits atomically.

    Never commits or catches errors: the owner decides its safety policy.
    """
    if category not in CATEGORIES or not isinstance(source, str) or not source or len(source) > 128:
        raise ValueError("journal category or source invalid")
    if not isinstance(event, str) or not event or len(event) > 128:
        raise ValueError("journal event invalid")
    if session_id is not None and (not isinstance(session_id, str) or len(session_id) > 128):
        raise ValueError("journal session ID invalid")
    timestamp = time.time() if observed_at_s is None else float(observed_at_s)
    if not math.isfinite(timestamp) or timestamp < 0:
        raise ValueError("journal timestamp invalid")
    await db.execute(
        "INSERT INTO charge_event_journal (observed_at_s,recorded_at_s,category,source,session_id,event,payload_json) "
        "VALUES (?,?,?,?,?,?,?)",
        (timestamp, time.time(), category, source, session_id, event, _json_payload(payload)),
    )


OBSERVED_CHANGES = {
    "output_on": ("lifecycle", "output_state_observed_change"),
    "stage": ("lifecycle", "stage_observed_change"),
    "control_owner": ("lifecycle", "owner_observed_change"),
    "is_cc": ("lifecycle", "cc_flag_observed_change"),
    "is_cv": ("lifecycle", "cv_flag_observed_change"),
    "set_voltage_v": ("command", "set_voltage_readback_change"),
    "set_current_a": ("command", "set_current_readback_change"),
    "ovp_triggered": ("protection", "ovp_flag_observed_change"),
    "ocp_triggered": ("protection", "ocp_flag_observed_change"),
}


async def append_observed_changes(db, *, current: Mapping[str, Any],
                                  observed_at_s: float, session_id: str | None = None) -> None:
    """Capture state differences, never assert their controller origin.

    Uses the last canonical measurement and deliberately skips unknown/NULL
    values. Called inside the same transaction as its accompanying sample.
    """
    async with db.execute(
        "SELECT payload_json FROM charge_event_journal "
        "WHERE category='measurement' AND event='telemetry_sample' "
        "ORDER BY seq DESC LIMIT 1"
    ) as cursor:
        previous_row = await cursor.fetchone()
    if previous_row is None:
        return
    previous = json.loads(previous_row[0])
    old_evidence = previous.get("source_evidence")
    new_evidence = current.get("source_evidence")
    if isinstance(old_evidence, Mapping) and isinstance(new_evidence, Mapping):
        from runtime.charge.telemetry_source_evidence import source_transitions
        for transition in source_transitions(old_evidence, new_evidence):
            await append_journal(
                db, category="fault", source="telemetry_source_health",
                event="source_health_changed", observed_at_s=observed_at_s,
                session_id=session_id, payload=transition,
            )
    for key, (category, event) in OBSERVED_CHANGES.items():
        before = previous.get(key)
        after = current.get(key)
        if before is None or after is None or before == after:
            continue
        await append_journal(
            db, category=category, source="telemetry_observed_diff",
            event=event, observed_at_s=observed_at_s, session_id=session_id,
            payload={"field": key, "previous": before, "observed": after,
                     "causation": "unknown_from_readback"},
        )


async def read_journal(db, *, after_seq: int = 0, limit: int = 200,
                       session_id: str | None = None) -> list[dict[str, Any]]:
    """Bounded cursor pagination; never mutates records or infers session owner."""
    if type(after_seq) is not int or after_seq < 0:
        raise ValueError("after_seq must be a non-negative integer")
    if type(limit) is not int or not (1 <= limit <= 1000):
        raise ValueError("journal page limit must be between 1 and 1000")
    if session_id is not None and (not isinstance(session_id, str) or not session_id or len(session_id) > 128):
        raise ValueError("invalid session filter")
    sql = ("SELECT seq,observed_at_s,recorded_at_s,category,source,session_id,event,payload_json "
           "FROM charge_event_journal WHERE seq > ?")
    params: list[Any] = [after_seq]
    if session_id is not None:
        sql += " AND session_id = ?"
        params.append(session_id)
    sql += " ORDER BY seq ASC LIMIT ?"
    params.append(limit)
    async with db.execute(sql, tuple(params)) as cursor:
        rows = await cursor.fetchall()
    return [{"seq": row[0], "observed_at_s": row[1], "recorded_at_s": row[2],
             "category": row[3], "source": row[4], "session_id": row[5],
             "event": row[6], "payload": json.loads(row[7])} for row in rows]


async def resolve_observed_session(db, *, payload: Mapping[str, Any],
                                   explicit_session_id: str | None = None) -> tuple[str | None, bool, bool]:
    """Correlate observed output epochs across restarts; do not infer true START.

    A session without an authoritative owner ID is explicitly marked observed,
    begins at its first ON telemetry sample, and is reconstructed from the last
    immutable measurement record rather than an in-memory-only counter.
    """
    import uuid
    owner = payload.get("control_owner")
    output_on = payload.get("output_on")
    if type(output_on) is not bool or owner not in {"HANDS_OFF", "AUTO", "MANUAL", "UNMANAGED"}:
        return explicit_session_id, False, False
    async with db.execute(
        "SELECT session_id,payload_json FROM charge_event_journal "
        "WHERE category='measurement' AND event='telemetry_sample' "
        "ORDER BY seq DESC LIMIT 1"
    ) as cursor:
        last = await cursor.fetchone()
    prior_id = last[0] if last is not None else None
    old = json.loads(last[1]) if last is not None else {}
    prior_on = old.get("output_on") is True
    old_owner = old.get("control_owner")
    if explicit_session_id:
        sid = explicit_session_id
    elif output_on:
        sid = (prior_id if prior_on and old_owner == owner and prior_id
               else "observed:" + uuid.uuid4().hex)
    else:
        sid = prior_id if prior_on and prior_id else None
    opened = bool(output_on and sid and (not prior_on or sid != prior_id or owner != old_owner))
    closed = bool(not output_on and prior_on and sid)
    return sid, opened, closed

async def find_unmatched_command_intents(db, *, limit: int = 200) -> list[dict[str, Any]]:
    """Read-only, bounded examination of durable intents without matching result.

    An unmatched intent means UNKNOWN outcome, never permission to repeat a
    physical command. The operation may have succeeded before process death.
    """
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("invalid reconciliation limit")
    # Select a bounded window of recent command intents. The associated receipt
    # is correlated by an opaque operation ID, never by equal voltage/current.
    async with db.execute(
        "SELECT seq,session_id,observed_at_s,payload_json "
        "FROM charge_event_journal WHERE category='command' "
        "AND event='operation_intent_before_dispatch' "
        "ORDER BY seq DESC LIMIT ?", (limit,)
    ) as cursor:
        intents = await cursor.fetchall()
    missing: list[dict[str, Any]] = []
    for seq, session_id, observed_at_s, payload_json in intents:
        payload = json.loads(payload_json)
        correlation_id = payload.get("correlation_id")
        if not isinstance(correlation_id, str):
            continue
        # JSON membership avoids interpreting arbitrary reason strings as IDs.
        async with db.execute(
            "SELECT 1 FROM charge_event_journal WHERE category='receipt' "
            "AND event='physical_port_operation_result' AND seq > ? "
            "AND json_extract(payload_json,'$.correlation_id')=? LIMIT 1",
            (seq, correlation_id),
        ) as cursor:
            found = await cursor.fetchone()
        if found is None:
            missing.append({"seq": seq, "session_id": session_id,
                            "observed_at_s": observed_at_s,
                            "operation": payload.get("operation"),
                            "correlation_id": correlation_id,
                            "outcome": "unknown_requires_readback"})
    return missing

async def inspect_journal_coverage(db, *, now_s: float | None = None,
                                   telemetry_max_age_s: float = 120.0,
                                   event_window: int = 500) -> dict[str, Any]:
    """Read-only evidence-coverage diagnostics, never a safety/actuation gate.

    Detects missed telemetry, unpaired normal commands, and post-result records
    explicitly marked as lacking a durable preintent. It does not guarantee
    completeness of paths which were never instrumented.
    """
    instant = time.time() if now_s is None else float(now_s)
    if not math.isfinite(instant) or instant < 0 or not math.isfinite(telemetry_max_age_s) or telemetry_max_age_s <= 0:
        raise ValueError("invalid coverage timestamps")
    if type(event_window) is not int or not 1 <= event_window <= 1000:
        raise ValueError("invalid coverage event window")
    async with db.execute("SELECT count(*),max(seq) FROM charge_event_journal") as cursor:
        total, last_seq = await cursor.fetchone()
    async with db.execute(
        "SELECT seq,recorded_at_s,payload_json FROM charge_event_journal "
        "WHERE category='measurement' AND event='telemetry_sample' "
        "ORDER BY seq DESC LIMIT 1"
    ) as cursor:
        row = await cursor.fetchone()
    telemetry_age = None if row is None else max(0.0, instant - float(row[1]))
    recent = await read_journal(db, after_seq=max(0, int(last_seq or 0)-event_window),
                                limit=event_window)
    emergency_post_only = {"request_verified_off", "disable"}
    without_preintent = sum(1 for item in recent
                            if item["event"] == "physical_port_operation_result"
                            and item["payload"].get("preintent_recorded") is False
                            and item["payload"].get("operation") not in emergency_post_only)
    unmatched = await find_unmatched_command_intents(db, limit=event_window)
    problems = []
    if row is None:
        problems.append("no_telemetry_samples")
    elif telemetry_age is not None and telemetry_age > telemetry_max_age_s:
        problems.append("telemetry_stale")
    if without_preintent:
        problems.append("receipts_missing_preintent")
    if unmatched:
        problems.append("unmatched_precommand_intents")
    return {
        "schema_version": 1, "source": "charge_event_journal", "read_only": True,
        "total_events": int(total), "last_seq": int(last_seq or 0),
        "latest_telemetry_seq": int(row[0]) if row is not None else None,
        "telemetry_age_s": telemetry_age,
        "receipts_missing_preintent_in_window": without_preintent,
        "unmatched_intents_in_window": len(unmatched),
        "problems": problems,
        "coverage_proven_complete": False,
    }
