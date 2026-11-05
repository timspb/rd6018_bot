"""Read-only charger trend summary from existing sensor_history SQLite.

This utility does not connect to ESP, Modbus, HA, systemd or the charge
controller; it never writes, acknowledges or authorizes a physical action.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3
from typing import Any


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def summarize_charge(db_path: Path, *, window_minutes: int = 30,
                     max_sample_age_seconds: int = 120,
                     now: datetime | None = None) -> dict[str, Any]:
    if not 1 <= window_minutes <= 1440 or not 1 <= max_sample_age_seconds <= 3600:
        raise ValueError("invalid observation window")
    if db_path.is_symlink() or not db_path.is_file():
        raise ValueError("database file missing or unsafe")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("current timestamp must be timezone aware")
    connection = sqlite3.connect(
        f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True, timeout=5
    )
    try:
        connection.execute("PRAGMA query_only=ON")
        row = connection.execute(
            "SELECT timestamp,voltage,current,power,temp_ext FROM sensor_history "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return {"read_only": True, "status": "NO_SAMPLES", "sample_count": 0}
        latest_at = _timestamp(row[0])
        age = (now - latest_at).total_seconds()
        if age < -60:
            return {"read_only": True, "status": "CLOCK_DISAGREEMENT",
                    "latest_sample_utc": latest_at.isoformat(), "sample_age_seconds": age}
        since = latest_at.timestamp() - window_minutes * 60
        # Window is anchored to the latest actual sample, not host clock.
        start_iso = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        # Limit rows to bound memory even when historical retention is unlimited.
        rows = connection.execute(
            "SELECT timestamp,voltage,current,power,temp_ext FROM sensor_history "
            "WHERE timestamp >= ? AND timestamp <= ? ORDER BY id DESC LIMIT 10000",
            (start_iso, row[0]),
        ).fetchall()
        rows.reverse()
    finally:
        connection.close()

    def metrics(index: int) -> dict[str, float | None]:
        values = [( _timestamp(r[0]), _finite(r[index])) for r in rows]
        good = [(t, v) for t, v in values if v is not None]
        if not good:
            return {"latest": None, "minimum": None, "maximum": None, "delta": None}
        return {"latest": _finite(row[index]),
                "minimum": min(v for _, v in good),
                "maximum": max(v for _, v in good),
                "delta": good[-1][1] - good[0][1] if len(good) > 1 else None}

    return {
        "read_only": True,
        "status": "FRESH" if age <= max_sample_age_seconds else "STALE",
        "latest_sample_utc": latest_at.isoformat(),
        "sample_age_seconds": round(age, 1),
        "window_minutes": window_minutes,
        "sample_count": len(rows),
        "window_span_seconds": round((_timestamp(rows[-1][0]) - _timestamp(rows[0][0])).total_seconds(), 1),
        "output_voltage_v": metrics(1),
        "output_current_a": metrics(2),
        "output_power_w": metrics(3),
        "external_temperature_c": metrics(4),
        "note": "Sensor-history trends only; independent output/protection/firmware evidence is required.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--minutes", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(summarize_charge(args.db, window_minutes=args.minutes),
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
