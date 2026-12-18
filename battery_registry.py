from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from uuid import uuid4
from typing import List, Optional

from database import get_db
from runtime.charge.evidence.service_assessment import FunctionalAssessment, ServiceReviewEvidence
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from pb_domain import (
    BatteryChemistry,
    BatteryCondition,
    BatteryIdentity,
    BatteryLifecycle,
    ChargeIntent,
)


@dataclass(frozen=True)
class BatteryRecord:
    identity: BatteryIdentity
    lifecycle: BatteryLifecycle
    registry_snapshot: str = ""
    instance_id: str = ""


@dataclass(frozen=True)
class RecoveryCycleEvidence:
    battery_id: str
    started_at: float
    intent: ChargeIntent
    condition_before: BatteryCondition = BatteryCondition.UNKNOWN
    completed_at: Optional[float] = None
    main_target_v: Optional[float] = None
    main_imin_a: Optional[float] = None
    main_time_to_target_s: Optional[float] = None
    main_ah_in: Optional[float] = None
    hv_target_v: Optional[float] = None
    hv_imin_a: Optional[float] = None
    hv_time_to_target_s: Optional[float] = None
    hv_reversal_delta_a: Optional[float] = None
    temp_start_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    max_dtemp_c_per_min: Optional[float] = None
    relax_v_5m: Optional[float] = None
    relax_v_15m: Optional[float] = None
    relax_v_1h: Optional[float] = None
    relax_v_12h: Optional[float] = None
    relax_v_24h: Optional[float] = None
    measured_capacity_ah: Optional[float] = None
    cca_a: Optional[float] = None
    internal_resistance_mohm: Optional[float] = None
    outcome: str = ""
    notes: str = ""
    battery_instance_id: str = ""


async def init_battery_registry() -> None:
    db = await get_db()
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS batteries (
            battery_id TEXT PRIMARY KEY,
            chemistry TEXT NOT NULL,
            nominal_capacity_ah REAL NOT NULL,
            manufacturer TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            condition TEXT NOT NULL DEFAULT 'unknown',
            water_added_total_ml REAL NOT NULL DEFAULT 0,
            water_added_per_cell_ml REAL,
            refill_timestamp REAL,
            cycles_since_refill INTEGER,
            measured_capacity_ah REAL,
            cca_a REAL,
            internal_resistance_mohm REAL,
            updated_at REAL NOT NULL,
            battery_instance_id TEXT NOT NULL DEFAULT ''
        )
        """
    )
    # D34.37: stable physical-instance key; cosmetic card corrections do
    # not rotate it. Existing unbound diagnostic rows remain UNKNOWN.
    async with db.execute("PRAGMA table_info(batteries)") as cur:
        columns={row[1] for row in await cur.fetchall()}
    if "battery_instance_id" not in columns:
        await db.execute(
            "ALTER TABLE batteries ADD COLUMN battery_instance_id "
            "TEXT NOT NULL DEFAULT ''")
    async with db.execute(
        "SELECT battery_id FROM batteries WHERE battery_instance_id=''") as cur:
        legacy_ids=[row[0] for row in await cur.fetchall()]
    for old_id in legacy_ids:
        await db.execute(
            "UPDATE batteries SET battery_instance_id=? "
            "WHERE battery_id=? AND battery_instance_id=''",
            (uuid4().hex,old_id))
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS recovery_cycles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id TEXT NOT NULL,
            started_at REAL NOT NULL,
            completed_at REAL,
            intent TEXT NOT NULL,
            condition_before TEXT NOT NULL,
            main_target_v REAL,
            main_imin_a REAL,
            main_time_to_target_s REAL,
            main_ah_in REAL,
            hv_target_v REAL,
            hv_imin_a REAL,
            hv_time_to_target_s REAL,
            hv_reversal_delta_a REAL,
            temp_start_c REAL,
            temp_max_c REAL,
            max_dtemp_c_per_min REAL,
            relax_v_5m REAL,
            relax_v_15m REAL,
            relax_v_1h REAL,
            relax_v_12h REAL,
            relax_v_24h REAL,
            measured_capacity_ah REAL,
            cca_a REAL,
            internal_resistance_mohm REAL,
            outcome TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            battery_instance_id TEXT NOT NULL DEFAULT '',
            FOREIGN KEY (battery_id) REFERENCES batteries(battery_id)
        )
        """
    )
    # Do not backfill old cycles: their physical battery ownership was
    # never recorded. They stay queryable in SQLite, not in current decisions.
    async with db.execute("PRAGMA table_info(recovery_cycles)") as cur:
        columns={row[1] for row in await cur.fetchall()}
    if "battery_instance_id" not in columns:
        await db.execute(
            "ALTER TABLE recovery_cycles ADD COLUMN battery_instance_id "
            "TEXT NOT NULL DEFAULT ''")
    # `battery_id + started_at` is the durable session identity. Keep old test/dev
    # databases migratable: if duplicates were created before this invariant existed,
    # retain the earliest row and remove the accidental retry copies first.
    await db.execute(
        """
        DELETE FROM recovery_cycles
        WHERE id NOT IN (
            SELECT MIN(id)
            FROM recovery_cycles
            GROUP BY battery_id, started_at
        )
        """
    )
    await db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_recovery_cycles_session "
        "ON recovery_cycles(battery_id, started_at)"
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_recovery_cycles_battery_started "
        "ON recovery_cycles(battery_id, started_at)"
    )
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS battery_service_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id TEXT NOT NULL,
            reviewed_at REAL NOT NULL,
            battery_snapshot TEXT NOT NULL,
            intent TEXT NOT NULL,
            recipe_scope TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            FOREIGN KEY (battery_id) REFERENCES batteries(battery_id)
        )
        """
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_service_review_battery ON battery_service_reviews(battery_id, id)"
    )
    # Battery-specific reviewed C20/series topology uses this SAME registry DB.
    # Its module owns the schema, not a second store or application root.
    from runtime.discharge.cc_registry import ensure_discharge_profile_schema
    await ensure_discharge_profile_schema(db)


async def upsert_battery(
    identity: BatteryIdentity,
    lifecycle: Optional[BatteryLifecycle] = None,
    *,
    updated_at: float,
    replace_instance: bool = False,
) -> None:
    # Replacement is explicit. A routine identity/card edit does not
    # silently turn history into a different physical battery.
    if type(replace_instance) is not bool:
        raise ValueError("replace_instance must be bool")
    if lifecycle is None:
        # Metadata-only updates must not erase the existing physical
        # specimen's charge/recovery history and longitudinal metrics.
        previous = await get_battery(identity.battery_id) if not replace_instance else None
        lifecycle = previous.lifecycle if previous is not None else BatteryLifecycle()
    db = await get_db()
    await db.execute(
        """
        INSERT INTO batteries (
            battery_id, chemistry, nominal_capacity_ah, manufacturer, model,
            condition, water_added_total_ml, water_added_per_cell_ml,
            refill_timestamp, cycles_since_refill, measured_capacity_ah,
            cca_a, internal_resistance_mohm, updated_at,
            battery_instance_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(battery_id) DO UPDATE SET
            chemistry=excluded.chemistry,
            nominal_capacity_ah=excluded.nominal_capacity_ah,
            manufacturer=excluded.manufacturer,
            model=excluded.model,
            condition=excluded.condition,
            water_added_total_ml=excluded.water_added_total_ml,
            water_added_per_cell_ml=excluded.water_added_per_cell_ml,
            refill_timestamp=excluded.refill_timestamp,
            cycles_since_refill=excluded.cycles_since_refill,
            measured_capacity_ah=excluded.measured_capacity_ah,
            cca_a=excluded.cca_a,
            internal_resistance_mohm=excluded.internal_resistance_mohm,
            updated_at=excluded.updated_at,
            battery_instance_id=CASE WHEN ? THEN excluded.battery_instance_id
                ELSE batteries.battery_instance_id END
        """,
        (
            identity.battery_id,
            identity.chemistry.value,
            identity.nominal_capacity_ah,
            identity.manufacturer,
            identity.model,
            lifecycle.condition.value,
            lifecycle.water_added_total_ml,
            lifecycle.water_added_per_cell_ml,
            lifecycle.refill_timestamp,
            lifecycle.cycles_since_refill,
            lifecycle.measured_capacity_ah,
            lifecycle.cca_a,
            lifecycle.internal_resistance_mohm,
            float(updated_at),
            uuid4().hex,
            int(replace_instance),
        ),
    )
    await db.commit()


async def get_battery(battery_id: str) -> Optional[BatteryRecord]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM batteries WHERE battery_id = ?",
        (battery_id,),
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None

    identity = BatteryIdentity(
        battery_id=row["battery_id"],
        chemistry=BatteryChemistry(row["chemistry"]),
        nominal_capacity_ah=float(row["nominal_capacity_ah"]),
        manufacturer=row["manufacturer"] or "",
        model=row["model"] or "",
    )
    lifecycle = BatteryLifecycle(
        condition=BatteryCondition(row["condition"]),
        water_added_total_ml=float(row["water_added_total_ml"] or 0.0),
        water_added_per_cell_ml=(
            float(row["water_added_per_cell_ml"])
            if row["water_added_per_cell_ml"] is not None
            else None
        ),
        refill_timestamp=(
            float(row["refill_timestamp"])
            if row["refill_timestamp"] is not None
            else None
        ),
        cycles_since_refill=(
            int(row["cycles_since_refill"])
            if row["cycles_since_refill"] is not None
            else None
        ),
        measured_capacity_ah=(
            float(row["measured_capacity_ah"])
            if row["measured_capacity_ah"] is not None
            else None
        ),
        cca_a=float(row["cca_a"]) if row["cca_a"] is not None else None,
        internal_resistance_mohm=(
            float(row["internal_resistance_mohm"])
            if row["internal_resistance_mohm"] is not None
            else None
        ),
    )
    return BatteryRecord(identity=identity, lifecycle=lifecycle,
                         registry_snapshot=_service_review_battery_snapshot(row),
                         instance_id=row["battery_instance_id"] or "")


async def mark_battery_refilled(
    battery_id: str,
    *,
    total_ml: float,
    per_cell_ml: Optional[float] = None,
    timestamp: float,
) -> BatteryRecord:
    record = await get_battery(battery_id)
    if record is None:
        raise KeyError(f"unknown battery_id: {battery_id}")
    lifecycle = record.lifecycle
    lifecycle.mark_refill(
        total_ml=total_ml,
        per_cell_ml=per_cell_ml,
        timestamp=timestamp,
    )
    await upsert_battery(record.identity, lifecycle, updated_at=timestamp)
    updated = await get_battery(battery_id)
    assert updated is not None
    return updated


async def record_recovery_cycle(evidence: RecoveryCycleEvidence) -> int:
    physical=await get_battery(evidence.battery_id)
    if physical is None:
        raise KeyError(f"unknown battery_id: {evidence.battery_id}")
    db = await get_db()
    cursor = await db.execute(
        """
        INSERT OR IGNORE INTO recovery_cycles (
            battery_id, started_at, completed_at, intent, condition_before,
            main_target_v, main_imin_a, main_time_to_target_s, main_ah_in,
            hv_target_v, hv_imin_a, hv_time_to_target_s, hv_reversal_delta_a,
            temp_start_c, temp_max_c, max_dtemp_c_per_min,
            relax_v_5m, relax_v_15m, relax_v_1h, relax_v_12h, relax_v_24h,
            measured_capacity_ah, cca_a, internal_resistance_mohm,
            outcome, notes, battery_instance_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            evidence.battery_id,
            evidence.started_at,
            evidence.completed_at,
            evidence.intent.value,
            evidence.condition_before.value,
            evidence.main_target_v,
            evidence.main_imin_a,
            evidence.main_time_to_target_s,
            evidence.main_ah_in,
            evidence.hv_target_v,
            evidence.hv_imin_a,
            evidence.hv_time_to_target_s,
            evidence.hv_reversal_delta_a,
            evidence.temp_start_c,
            evidence.temp_max_c,
            evidence.max_dtemp_c_per_min,
            evidence.relax_v_5m,
            evidence.relax_v_15m,
            evidence.relax_v_1h,
            evidence.relax_v_12h,
            evidence.relax_v_24h,
            evidence.measured_capacity_ah,
            evidence.cca_a,
            evidence.internal_resistance_mohm,
            evidence.outcome,
            evidence.notes,
            physical.instance_id,
        ),
    )
    inserted = cursor.rowcount == 1
    await cursor.close()

    async with db.execute(
        "SELECT id FROM recovery_cycles WHERE battery_id = ? AND started_at = ?",
        (evidence.battery_id, evidence.started_at),
    ) as id_cursor:
        row = await id_cursor.fetchone()
    if row is None:
        await db.rollback()
        raise RuntimeError("recovery cycle insert did not produce a durable row")
    row_id = int(row["id"])

    # A retry of the same completed runtime must not increment lifecycle counters or
    # replace longitudinal metrics a second time. Only the first durable insert owns
    # the lifecycle side effect.
    if inserted and evidence.completed_at is not None:
        record = await get_battery(evidence.battery_id)
        assert record is not None
        lifecycle = record.lifecycle
        lifecycle.record_completed_cycle()
        if evidence.measured_capacity_ah is not None:
            lifecycle.measured_capacity_ah = evidence.measured_capacity_ah
        if evidence.cca_a is not None:
            lifecycle.cca_a = evidence.cca_a
        if evidence.internal_resistance_mohm is not None:
            lifecycle.internal_resistance_mohm = evidence.internal_resistance_mohm
        await upsert_battery(
            record.identity,
            lifecycle,
            updated_at=evidence.completed_at,
        )
    else:
        await db.commit()

    return row_id


async def list_recovery_cycles(
    battery_id: str,
    *,
    limit: int = 20,
) -> List[RecoveryCycleEvidence]:
    physical=await get_battery(battery_id)
    if physical is None:
        return []
    db = await get_db()
    async with db.execute(
        """
        SELECT * FROM recovery_cycles
        WHERE battery_id = ? AND battery_instance_id = ?
        ORDER BY started_at DESC, id DESC
        LIMIT ?
        """,
        (battery_id,physical.instance_id,max(1, int(limit))),
    ) as cursor:
        rows = await cursor.fetchall()

    result: List[RecoveryCycleEvidence] = []
    for row in reversed(rows):
        result.append(
            RecoveryCycleEvidence(
                battery_id=row["battery_id"],
                started_at=float(row["started_at"]),
                completed_at=(
                    float(row["completed_at"])
                    if row["completed_at"] is not None
                    else None
                ),
                intent=ChargeIntent(row["intent"]),
                condition_before=BatteryCondition(row["condition_before"]),
                main_target_v=row["main_target_v"],
                main_imin_a=row["main_imin_a"],
                main_time_to_target_s=row["main_time_to_target_s"],
                main_ah_in=row["main_ah_in"],
                hv_target_v=row["hv_target_v"],
                hv_imin_a=row["hv_imin_a"],
                hv_time_to_target_s=row["hv_time_to_target_s"],
                hv_reversal_delta_a=row["hv_reversal_delta_a"],
                temp_start_c=row["temp_start_c"],
                temp_max_c=row["temp_max_c"],
                max_dtemp_c_per_min=row["max_dtemp_c_per_min"],
                relax_v_5m=row["relax_v_5m"],
                relax_v_15m=row["relax_v_15m"],
                relax_v_1h=row["relax_v_1h"],
                relax_v_12h=row["relax_v_12h"],
                relax_v_24h=row["relax_v_24h"],
                measured_capacity_ah=row["measured_capacity_ah"],
                cca_a=row["cca_a"],
                internal_resistance_mohm=row["internal_resistance_mohm"],
                outcome=row["outcome"] or "",
                notes=row["notes"] or "",
                battery_instance_id=row["battery_instance_id"] or "",
            )
        )
    return result


@dataclass(frozen=True)
class StoredServiceReview:
    review_id: int
    identity: BatteryIdentity
    condition: BatteryCondition
    reviewed_at: float
    intent: ChargeIntent
    recipe_scope: str
    evidence: ServiceReviewEvidence
    current: bool


_SERVICE_REVIEW_SNAPSHOT_FIELDS = (
    "battery_id", "chemistry", "nominal_capacity_ah", "manufacturer",
    "model", "condition", "refill_timestamp", "updated_at",
    "measured_capacity_ah", "cca_a", "internal_resistance_mohm",
    "water_added_total_ml", "water_added_per_cell_ml", "cycles_since_refill",
    "battery_instance_id",
)


def _service_review_battery_snapshot(row) -> str:
    # The same exact fields guard the optional review compare-and-insert.
    return json.dumps({key: row[key] for key in _SERVICE_REVIEW_SNAPSHOT_FIELDS},
                      sort_keys=True, allow_nan=False)


async def record_service_review(
    battery_id: str, *, intent: ChargeIntent, recipe_scope: str,
    evidence: ServiceReviewEvidence, reviewed_at: float,
    expected_latest_review_id: int = -1,
    expected_battery_snapshot: str | None = None,
) -> int:
    """Append to the existing registry, never actuating a charge.

    By default (-1) preserve the original writer contract. For an operator
    read/modify/write of an existing review, 0 means no prior review and a
    positive ID pins its most recent predecessor. The INSERT is one SQLite
    statement that simultaneously checks the battery snapshot and last review
    ID, so a concurrent manual review or battery update cannot be overwritten.
    """
    if (type(expected_latest_review_id) is not int
            or expected_latest_review_id < -1):
        raise ValueError("expected_latest_review_id_invalid")
    if expected_battery_snapshot is not None and (
        not isinstance(expected_battery_snapshot, str)
        or not expected_battery_snapshot.strip()
        or expected_latest_review_id < 0
    ):
        raise ValueError("expected_battery_snapshot_invalid")
    if not isinstance(intent, ChargeIntent):
        raise ValueError("known charge intent required")
    if not isinstance(evidence, ServiceReviewEvidence):
        raise ValueError("typed evidence required")
    if (intent in {ChargeIntent.NORMAL, ChargeIntent.DIAGNOSTIC}
            and (evidence.desulfation_domain is not None or evidence.reviewed_budget is not None)):
        raise ValueError("ordinary service assessment cannot carry a recovery exposure domain")
    if not isinstance(recipe_scope, str) or not recipe_scope.strip():
        raise ValueError("review requires a program identity")
    if evidence.desulfation_domain is not None:
        parts = recipe_scope.split(":")
        if (len(parts) != 3 or parts[0] not in {"native", "step"}
                or not parts[1] or not parts[2].isascii() or not parts[2].isdigit()
                or int(parts[2]) <= 0 or str(int(parts[2])) != parts[2]):
            raise ValueError("numeric DESULF domain requires an explicit recipe version")
    if evidence.mix_objective is not None and intent not in {
            ChargeIntent.RECOVERY, ChargeIntent.CONDITIONING}:
        raise ValueError("mix_objective_requires_recovery_or_conditioning")
    if evidence.functional_comparison is not None:
        pair = evidence.functional_comparison
        if pair.before.battery_id != battery_id or pair.after.battery_id != battery_id:
            raise ValueError("functional_comparison_battery_identity_mismatch")
        if pair.after.measured_at_s > reviewed_at:
            raise ValueError("functional_comparison_after_review_time")
    if not math.isfinite(reviewed_at) or reviewed_at <= 0:
        raise ValueError("invalid review timestamp")
    db = await get_db()
    async with db.execute("SELECT * FROM batteries WHERE battery_id = ?", (battery_id,)) as cursor:
        row = await cursor.fetchone()
    if row is None:
        raise KeyError("unknown battery")
    if evidence.mix_objective is not None:
        from pb_domain import BatteryChemistry
        profile_chemistry={"Ca/Ca": BatteryChemistry.CA_CA, "EFB": BatteryChemistry.EFB}
        if (evidence.mix_objective.profile not in profile_chemistry
                or BatteryChemistry(row["chemistry"]) is not profile_chemistry[
                    evidence.mix_objective.profile]):
            raise ValueError("mix_objective_battery_chemistry_mismatch")
    if evidence.manufacturer_finish_review is not None:
        from pb_domain import BatteryChemistry
        if (evidence.manufacturer_finish_review.manufacturer != row["manufacturer"]
                or evidence.manufacturer_finish_review.model != row["model"]
                or evidence.manufacturer_finish_review.chemistry is not BatteryChemistry(row["chemistry"])):
            raise ValueError("manufacturer_finish_battery_model_mismatch")
    snapshot = _service_review_battery_snapshot(row)
    if expected_battery_snapshot is not None and snapshot != expected_battery_snapshot:
        raise ValueError("service_review_battery_snapshot_changed")
    payload = asdict(evidence)
    payload["function"] = evidence.function.value
    values = (battery_id, reviewed_at, snapshot, intent.value,
              recipe_scope, json.dumps(payload))
    if expected_latest_review_id >= 0:
        # Atomic preimage and latest-review check. No separate lock, DB or
        # transaction owner; the existing registry is still the only writer.
        conditions = " AND ".join(
            f"b.{name} IS ?" for name in _SERVICE_REVIEW_SNAPSHOT_FIELDS
        )
        async with db.execute(
            "INSERT INTO battery_service_reviews "
            "(battery_id, reviewed_at, battery_snapshot, intent, recipe_scope, evidence_json) "
            "SELECT ?, ?, ?, ?, ?, ? FROM batteries AS b "
            f"WHERE b.battery_id = ? AND {conditions} "
            "AND COALESCE((SELECT MAX(id) FROM battery_service_reviews "
            "WHERE battery_id = b.battery_id), 0) = ?",
            (*values, battery_id,
             *(row[name] for name in _SERVICE_REVIEW_SNAPSHOT_FIELDS),
             expected_latest_review_id),
        ) as cursor:
            created = cursor.rowcount == 1
            review_id = int(cursor.lastrowid) if created else None
        await db.commit()
        if not created:
            raise ValueError("service_review_preimage_or_latest_review_changed")
        return review_id
    async with db.execute(
        """INSERT INTO battery_service_reviews
           (battery_id, reviewed_at, battery_snapshot, intent, recipe_scope, evidence_json)
           VALUES (?, ?, ?, ?, ?, ?)""", values,
    ) as cursor:
        review_id = int(cursor.lastrowid)
    await db.commit()
    return review_id


async def latest_service_review(battery_id: str, *, db=None,
                                intent: ChargeIntent | None = None,
                                recipe_scope: str | None = None) -> Optional[StoredServiceReview]:
    """Read current registry and latest matching immutable method assessment.

    Omitting intent/scope preserves the established standalone LATEST review.
    A composed D18 programme instead selects the newest independently
    reviewed *method identity* while keeping every original review unchanged.
    Different methods do not supersede each other; a later revision of the
    SAME intent/scope does supersede its preceding approval. This is a read
    of the original append-only registry, never a new service-review writer.
    """
    if db is None:
        db = await get_db()
    # Transaction callers may use a dedicated connection to the same DB.
    # Leave the caller's transaction and connection ownership unchanged.
    if db.row_factory is None:
        import aiosqlite
        db.row_factory = aiosqlite.Row
    if intent is not None and not isinstance(intent,ChargeIntent):
        raise ValueError("service method intent must be typed")
    if recipe_scope is not None and (
            not isinstance(recipe_scope,str) or not recipe_scope.strip()):
        raise ValueError("service method scope must be nonempty")
    where="battery_id = b.battery_id"
    params=[]
    if intent is not None:
        where+=" AND intent = ?"
        params.append(intent.value)
    if recipe_scope is not None:
        where+=" AND recipe_scope = ?"
        params.append(recipe_scope)
    sql=(
        "SELECT b.*, r.id AS review_id, r.reviewed_at, r.battery_snapshot, "
        "r.intent AS review_intent, r.recipe_scope, r.evidence_json "
        "FROM batteries b JOIN battery_service_reviews r ON r.id = "
        f"(SELECT MAX(id) FROM battery_service_reviews WHERE {where}) "
        "WHERE b.battery_id = ?"
    )
    async with db.execute(sql,(*params,battery_id)) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None
    payload = json.loads(row["evidence_json"])
    payload["function"] = FunctionalAssessment(payload["function"])
    if payload.get("desulfation_domain") is not None:
        payload["desulfation_domain"] = DesulfationResearchDomain(**payload["desulfation_domain"])
    if payload.get("reviewed_budget") is not None:
        from runtime.charge.evidence.reviewed_budget_plan import reviewed_budget_from_document
        payload["reviewed_budget"] = reviewed_budget_from_document(payload["reviewed_budget"])
    if payload.get("manufacturer_finish_review") is not None:
        from runtime.charge.evidence.manufacturer_finish_review import manufacturer_finish_from_document
        payload["manufacturer_finish_review"] = manufacturer_finish_from_document(
            payload["manufacturer_finish_review"])
    if payload.get("mix_objective") is not None:
        from runtime.charge.evidence.service_assessment import MixObjective,MixPurpose
        raw_mix=payload["mix_objective"]
        if "purpose" in raw_mix:
            raw_mix={**raw_mix,"purpose":MixPurpose(raw_mix["purpose"])}
        payload["mix_objective"] = MixObjective(**raw_mix)
    if "reviewed_desulf_alternatives" in payload:
        from runtime.charge.evidence.reviewed_desulf_alternatives import (
            alternatives_from_document,
        )
        payload["reviewed_desulf_alternatives"] = alternatives_from_document(
            payload["reviewed_desulf_alternatives"])
    if payload.get("functional_comparison") is not None:
        from runtime.charge.evidence.functional_comparison import functional_comparison_from_document
        payload["functional_comparison"] = functional_comparison_from_document(payload["functional_comparison"])
    return StoredServiceReview(
        review_id=int(row["review_id"]), reviewed_at=float(row["reviewed_at"]),
        identity=BatteryIdentity(row["battery_id"], BatteryChemistry(row["chemistry"]),
                                 float(row["nominal_capacity_ah"]), row["manufacturer"], row["model"]),
        condition=BatteryCondition(row["condition"]), intent=ChargeIntent(row["review_intent"]),
        recipe_scope=row["recipe_scope"], evidence=ServiceReviewEvidence(**payload),
        current=row["battery_snapshot"] == _service_review_battery_snapshot(row),
    )
