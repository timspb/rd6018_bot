"""Original SQLite battery-diagnostics store for on-demand D01 snapshots.

D34.36 upgrades D34.35 in place without discarding legacy records. A
per-battery Native voltage reading key is unique: repeat clicks never create
a second measured point or a fictional relaxation/retention interval.
"""
from __future__ import annotations

from database import get_db
from runtime.charge.evidence.passive_rd_d01 import PassiveRdD01


_NEW_SOURCE_COLUMNS=(
    ("reading_identity","TEXT NOT NULL DEFAULT ''"),
    ("source_identity","TEXT NOT NULL DEFAULT ''"),
    ("process_epoch","TEXT NOT NULL DEFAULT ''"),
    ("voltage_source_stamp_s","REAL"),
    ("temperature_source_stamp_s","REAL"),
    ("battery_instance_id","TEXT NOT NULL DEFAULT ''"),
)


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
            reading_identity TEXT NOT NULL DEFAULT '',
            source_identity TEXT NOT NULL DEFAULT '',
            process_epoch TEXT NOT NULL DEFAULT '',
            voltage_source_stamp_s REAL,
            temperature_source_stamp_s REAL,
            battery_instance_id TEXT NOT NULL DEFAULT '',
            FOREIGN KEY (battery_id) REFERENCES batteries(battery_id)
        )
    """)
    # D34.35 rows have no original sensor-specific timestamp or process
    # epoch. Keep those rows visible, but do not manufacture them on migrate.
    async with db.execute("PRAGMA table_info(battery_d01_passive_rd)") as cur:
        columns={row[1] for row in await cur.fetchall()}
    for column,definition in _NEW_SOURCE_COLUMNS:
        if column not in columns:
            await db.execute(
                f"ALTER TABLE battery_d01_passive_rd ADD COLUMN "
                f"{column} {definition}")
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_d01_passive_battery_time "
        "ON battery_d01_passive_rd(battery_id,measured_at_s,id)")
    await db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_d01_native_reading "
        "ON battery_d01_passive_rd(battery_id,registry_snapshot,reading_identity) "
        "WHERE reading_identity!=''")
    await db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_d01_native_instance_reading "
        "ON battery_d01_passive_rd(battery_id,battery_instance_id,reading_identity) "
        "WHERE battery_instance_id!='' AND reading_identity!=''")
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
        output_off_reference=row["output_off_reference"],
        reading_identity=row["reading_identity"] or "",
        source_identity=row["source_identity"] or "",
        process_epoch=row["process_epoch"] or "",
        voltage_source_stamp_s=row["voltage_source_stamp_s"],
        temperature_source_stamp_s=row["temperature_source_stamp_s"],
        battery_instance_id=row["battery_instance_id"] or "")


async def latest_passive_rd_d01(battery_id:str)->PassiveRdD01|None:
    from battery_registry import get_battery
    current=await get_battery(battery_id)
    if current is None:
        return None
    db=await get_db()
    # Append order, not a local operator wall clock, identifies the last
    # received Native callback. Operator wall time can jump backwards.
    async with db.execute(
        "SELECT * FROM battery_d01_passive_rd WHERE battery_id=? "
        "AND (battery_instance_id=? OR "
        "(battery_instance_id='' AND registry_snapshot=?)) "
        "ORDER BY id DESC LIMIT 1",
        (battery_id,current.instance_id,current.registry_snapshot)) as cur:
        row=await cur.fetchone()
    return _from_row(row) if row is not None else None


async def append_passive_rd_d01(
        sample:PassiveRdD01)->tuple[int,bool]:
    """Append one physical Native U sample, atomically de-duplicated.

    Returns the original row ID if another Telegram click already recorded
    exactly this sensor reading. Uses the same existing SQLite connection.
    """
    if not isinstance(sample,PassiveRdD01) or not sample.reading_identity:
        raise ValueError("qualified uniquely identified Native RD D01 required")
    from battery_registry import get_battery
    current=await get_battery(sample.battery_id)
    if (current is None
            or current.registry_snapshot!=sample.registry_snapshot
            or (sample.battery_instance_id
                and sample.battery_instance_id!=current.instance_id)):
        raise ValueError("D01 battery registry changed before measurement append")
    db=await get_db()
    async with db.execute(
        "INSERT OR IGNORE INTO battery_d01_passive_rd "
        "(battery_id,registry_snapshot,measured_at_s,voltage_v,current_a,"
        "external_temp_c,native_epoch,source_stamp_s,output_off_reference,"
        "reading_identity,source_identity,process_epoch,"
        "voltage_source_stamp_s,temperature_source_stamp_s,"
        "battery_instance_id) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sample.battery_id,sample.registry_snapshot,sample.measured_at_s,
         sample.voltage_v,sample.current_a,sample.external_temp_c,
         sample.native_epoch,sample.source_stamp_s,sample.output_off_reference,
         sample.reading_identity,sample.source_identity,sample.process_epoch,
         sample.voltage_source_stamp_s,sample.temperature_source_stamp_s,
         current.instance_id),
    ) as cur:
        created=cur.rowcount==1
        inserted=int(cur.lastrowid) if created else None
    if not created:
        # Unique native key only. Never return an unrelated conflicting row.
        async with db.execute(
            "SELECT id FROM battery_d01_passive_rd "
            "WHERE battery_id=? AND reading_identity=? AND "
            "battery_instance_id=? ORDER BY id DESC LIMIT 1",
            (sample.battery_id,sample.reading_identity,current.instance_id),
        ) as cur:
            row=await cur.fetchone()
        if row is None:
            raise RuntimeError("D01 Native duplicate could not be resolved")
        inserted=int(row["id"])
    await db.commit()
    return inserted,created


async def record_passive_rd_d01(sample:PassiveRdD01)->int:
    """Preserve D34.35 caller API; duplicate reads get the same row ID."""
    row_id,_=await append_passive_rd_d01(sample)
    return row_id


__all__=[
    "init_passive_rd_d01_store","latest_passive_rd_d01",
    "record_passive_rd_d01","append_passive_rd_d01",
]
