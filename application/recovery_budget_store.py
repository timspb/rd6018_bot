"""Append-only revision journal in the existing battery SQLite database.

No new DB or hardware owner. Explicit BEGIN IMMEDIATE on a dedicated
connection to the same DB prevents interleaving the transaction with
unrelated history writes using database.get_db(). Return only after commit.
This is a software ledger, not a physical authorization or restore path.
"""
from __future__ import annotations
from dataclasses import asdict
import json
import aiosqlite
import database
from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,ScopeLimits,PhaseLimits,BudgetPlan,ElapsedBounds,
    ExposureReservation,OffSettlement,BudgetLedger,ProgramRetirement,
    reserve_exposure,settle_exposure,retire_program,
)

_TABLE="recovery_budget_revisions"
_SCHEMA=f"""CREATE TABLE IF NOT EXISTS {_TABLE} (
    session_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    battery_id TEXT NOT NULL,
    review_id INTEGER NOT NULL,
    event TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(session_id,revision)
)"""
_REVIEW_INDEX=f"""CREATE UNIQUE INDEX IF NOT EXISTS recovery_budget_review_once
    ON {_TABLE}(battery_id,review_id) WHERE event='BEGIN'"""


def _encode(value):
    return json.dumps(asdict(value),sort_keys=True,separators=(",",":"),allow_nan=False)


def _limits(data):
    return ScopeLimits(DesulfationResearchDomain(**data["domain"]),
                       data["max_wall_s"],data["max_attempts"])


def _initial(payload):
    d=json.loads(payload)
    if set(d)!={"plan","origin","initial_off_reference","entries","invalid_reason","retirement"} or d["entries"] or d["invalid_reason"] is not None or d["retirement"] is not None:
        raise ValueError("invalid ledger origin")
    plan=d["plan"]
    return BudgetLedger(
        BudgetPlan(BudgetIdentity(**plan["identity"]),_limits(plan["program"]),
                   tuple(PhaseLimits(p["phase_id"],_limits(p["limits"])) for p in plan["phases"])),
        ElapsedBounds(**d["origin"]),d["initial_off_reference"])


def _reservation(payload):
    d=json.loads(payload)
    d["at"]=ElapsedBounds(**d["at"])
    return ExposureReservation(**d)


def _settlement(payload):
    d=json.loads(payload)
    if d["at"] is not None:
        d["at"]=ElapsedBounds(**d["at"])
    return OffSettlement(**d)


async def _read(db,identity):
    async with db.execute(f"SELECT revision,event,payload,battery_id,review_id FROM {_TABLE} WHERE session_id=? ORDER BY revision",
                          (identity.session_id,)) as cursor:
        rows=await cursor.fetchall()
    if not rows:
        raise KeyError("budget ledger missing")
    ledger=None
    for index,(revision,event,payload,battery_id,review_id) in enumerate(rows):
        if (revision!=index or battery_id!=identity.battery_id or review_id!=identity.review_id):
            raise ValueError("budget revision gap")
        if index==0 and event=="BEGIN":
            ledger=_initial(payload)
            if ledger.plan.identity!=identity:
                raise ValueError("budget identity mismatch")
        elif ledger is not None and index>0 and event=="RESERVE":
            ledger=reserve_exposure(ledger,_reservation(payload))
        elif ledger is not None and index>0 and event=="SETTLE":
            ledger=settle_exposure(ledger,_settlement(payload))
        elif ledger is not None and index>0 and event=="RETIRE":
            ledger=retire_program(ledger,ProgramRetirement(**json.loads(payload)))
        else:
            raise ValueError("invalid budget journal event")
    return len(rows)-1,ledger


async def _begin(db):
    await db.execute("PRAGMA synchronous=FULL")
    await db.execute("BEGIN IMMEDIATE")
    await db.execute(_SCHEMA)
    await db.execute(_REVIEW_INDEX)


async def create_budget(ledger: BudgetLedger):
    if ledger.entries or ledger.invalid_reason is not None or ledger.retirement is not None:
        raise ValueError("only a new pre-exposure ledger can be created")
    async with aiosqlite.connect(database.DB_PATH) as db:
        await _begin(db)
        identity=ledger.plan.identity
        async with db.execute(f"""SELECT r.session_id FROM {_TABLE} r
             WHERE r.battery_id=? AND r.revision=(SELECT MAX(s.revision) FROM {_TABLE} s
             WHERE s.session_id=r.session_id) AND r.event!='RETIRE' LIMIT 1""",
             (identity.battery_id,)) as cursor:
            if await cursor.fetchone() is not None:
                raise ValueError("previous battery budget not retired")
        await db.execute(f"INSERT INTO {_TABLE}(session_id,revision,battery_id,review_id,event,payload) VALUES (?,0,?,?,'BEGIN',?)",
                         (identity.session_id,identity.battery_id,identity.review_id,_encode(ledger)))
        await db.commit()
    return 0,ledger


async def read_budget(identity: BudgetIdentity):
    async with aiosqlite.connect(database.DB_PATH) as db:
        await db.execute(_SCHEMA)
        return await _read(db,identity)


async def _advance(identity,expected_revision,event,value):
    if type(expected_revision) is not int or expected_revision<0:
        raise ValueError("expected revision required")
    async with aiosqlite.connect(database.DB_PATH) as db:
        await _begin(db)
        revision,ledger=await _read(db,identity)
        if revision!=expected_revision:
            raise ValueError("budget revision conflict; reconcile, never resend")
        if event=="RESERVE":
            updated=reserve_exposure(ledger,value)
        elif event=="SETTLE":
            updated=settle_exposure(ledger,value)
        elif event=="RETIRE":
            updated=retire_program(ledger,value)
        else:
            raise ValueError("unsupported transition")
        await db.execute(f"INSERT INTO {_TABLE}(session_id,revision,battery_id,review_id,event,payload) VALUES (?,?,?,?,?,?)",
                         (identity.session_id,revision+1,identity.battery_id,identity.review_id,event,_encode(value)))
        await db.commit()
    return revision+1,updated


async def reserve_budget(identity,expected_revision,proposal: ExposureReservation):
    return await _advance(identity,expected_revision,"RESERVE",proposal)


async def settle_budget(identity,expected_revision,settlement: OffSettlement):
    return await _advance(identity,expected_revision,"SETTLE",settlement)


async def retire_budget(identity,expected_revision,retirement: ProgramRetirement):
    return await _advance(identity,expected_revision,"RETIRE",retirement)
