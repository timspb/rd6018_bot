"""Reviewed C20/series topology metadata in the EXISTING battery registry DB.

Not a second database, battery catalog or physical authority. Metadata is tied
to battery_instance_id: replacing the physical specimen invalidates the review.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import time
from typing import Any

from battery_registry import get_battery
from database import get_db
from runtime.discharge.cc_profiles import BatteryCCSource


class DischargeProfileUnavailable(ValueError):
    """No reviewed method / topology for this physical battery instance."""


async def ensure_discharge_profile_schema(db: Any) -> None:
    await db.execute("""
        CREATE TABLE IF NOT EXISTS battery_discharge_profiles (
            battery_id TEXT PRIMARY KEY NOT NULL,
            battery_instance_id TEXT NOT NULL,
            c20_ah REAL NOT NULL,
            series_cells INTEGER NOT NULL,
            nominal_pack_v REAL NOT NULL,
            c20_pack_cutoff_v REAL NOT NULL,
            method_reference TEXT NOT NULL,
            reviewed_at REAL NOT NULL,
            FOREIGN KEY (battery_id) REFERENCES batteries(battery_id)
        )
    """)
    await db.commit()


async def get_reviewed_cc_profile(battery_id: str) -> BatteryCCSource | None:
    """Return no profile for a different specimen or missing review."""
    record = await get_battery(battery_id)
    if record is None or not record.instance_id:
        return None
    db = await get_db()
    async with db.execute(
        "SELECT * FROM battery_discharge_profiles WHERE battery_id=?",
        (battery_id,),
    ) as cur:
        row = await cur.fetchone()
    if row is None or row["battery_instance_id"] != record.instance_id:
        return None
    if not row["method_reference"].strip():
        return None
    return BatteryCCSource(
        battery_id=battery_id,
        c20_ah=row["c20_ah"], series_cells=row["series_cells"],
        nominal_pack_v=row["nominal_pack_v"],
        c20_pack_cutoff_v=row["c20_pack_cutoff_v"],
        profile_reference=row["method_reference"],
    )


async def put_reviewed_cc_profile(
    source: BatteryCCSource, *, reviewed_at: float | None = None,
) -> None:
    """Explicit source-backed method review; never authorized by a UI guess."""
    if not isinstance(source, BatteryCCSource):
        raise TypeError("typed_C20_review_required")
    if source.profile_reference.startswith("provisional:"):
        raise ValueError("unreviewed_provisional_profile_cannot_be_persisted")
    record = await get_battery(source.battery_id)
    if record is None or not record.instance_id:
        raise DischargeProfileUnavailable("physical_battery_instance_required")
    if reviewed_at is None:
        reviewed_at = time()
    from math import isfinite
    if type(reviewed_at) not in (float, int) or not isfinite(reviewed_at) or reviewed_at <= 0:
        raise ValueError("valid_review_timestamp_required")
    db = await get_db()
    await db.execute("""
        INSERT INTO battery_discharge_profiles
        (battery_id,battery_instance_id,c20_ah,series_cells,nominal_pack_v,
         c20_pack_cutoff_v,method_reference,reviewed_at)
        VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(battery_id) DO UPDATE SET
          battery_instance_id=excluded.battery_instance_id,
          c20_ah=excluded.c20_ah,
          series_cells=excluded.series_cells,
          nominal_pack_v=excluded.nominal_pack_v,
          c20_pack_cutoff_v=excluded.c20_pack_cutoff_v,
          method_reference=excluded.method_reference,
          reviewed_at=excluded.reviewed_at
    """, (
        source.battery_id, record.instance_id, source.c20_ah,
        source.series_cells, source.nominal_pack_v,
        source.c20_pack_cutoff_v, source.profile_reference, float(reviewed_at),
    ))
    await db.commit()
