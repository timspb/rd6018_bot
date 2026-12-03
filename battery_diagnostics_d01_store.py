"""Operator-requested, append-only D01 samples in existing battery SQLite DB.

No new automatic recorder or poller. Only a user click writes a proven
original Native RD output-off observation.
"""
from __future__ import annotations

from database import get_db
from runtime.charge.evidence.passive_rd_d01 import PassiveRdD01


async def init_passive_rd_d01_store()->None:
    db=await get_db()
    await db.execute("""
        CREATE TABLE IF NOT EXISTS battery_d01_passive_rd (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id TEXT NOT NULL,
            registry_snapshot TEXT NOT NULL,
            measured_at_s REAL NOT NULL,
            voltage_v REAL NOT NULL,
            current_a REAL NOT NULL,
            external_temp_c REAL NOT NULL,
            native_epoch TEXT NOT NULL,
            source_stamp_s REAL NOT NULL,
            output_off_reference TEXT NOT NULL,
            FOREIGN KEY (battery_id) REFERENCES batteries(battery_id)
        )
    """)
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_d01_passive_battery_time "
        "ON battery_d01_passive_rd(battery_id,measured_at_s,id)")
    await db.commit()


def _from_row(row)->PassiveRdD01:
    return PassiveRdD01(
        battery_id=row["battery_id"],
        registry_snapshot=row["registry_snapshot"],
        measured_at_s=float(row["measured_at_s"]),
        voltage_v=float(row["voltage_v"]),
        current_a=float(row["current_a"]),
        external_temp_c=float(row["external_temp_c"]),
        native_epoch=row["native_epoch"],
        source_stamp_s=float(row["source_stamp_s"]),
        output_off_reference=row["output_off_reference"])


async def latest_passive_rd_d01(battery_id:str)->PassiveRdD01|None:
    db=await get_db()
    async with db.execute(
        "SELECT * FROM battery_d01_passive_rd WHERE battery_id=? "
        "ORDER BY measured_at_s DESC,id DESC LIMIT 1",(battery_id,)
    ) as cur:
        row=await cur.fetchone()
    return _from_row(row) if row is not None else None


async def record_passive_rd_d01(sample:PassiveRdD01)->int:
    if not isinstance(sample,PassiveRdD01):
        raise ValueError("qualified exact-battery RD D01 snapshot required")
    from battery_registry import get_battery
    current=await get_battery(sample.battery_id)
    if current is None or current.registry_snapshot!=sample.registry_snapshot:
        raise ValueError("D01 battery registry changed before measurement append")
    db=await get_db()
    cursor=await db.execute(
        "INSERT INTO battery_d01_passive_rd "
        "(battery_id,registry_snapshot,measured_at_s,voltage_v,current_a,"
        "external_temp_c,native_epoch,source_stamp_s,output_off_reference) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (sample.battery_id,sample.registry_snapshot,sample.measured_at_s,
         sample.voltage_v,sample.current_a,sample.external_temp_c,
         sample.native_epoch,sample.source_stamp_s,sample.output_off_reference))
    row_id=int(cursor.lastrowid)
    await cursor.close()
    await db.commit()
    return row_id


__all__=[
    "init_passive_rd_d01_store","latest_passive_rd_d01",
    "record_passive_rd_d01",
]
