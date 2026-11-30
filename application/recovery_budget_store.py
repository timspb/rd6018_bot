"""Append-only revision journal in the existing battery SQLite database.

No new DB or hardware owner. Explicit BEGIN IMMEDIATE on a dedicated
connection to the same DB prevents interleaving the transaction with
unrelated history writes using database.get_db(). Return only after commit.
This is a software ledger, not a physical authorization or restore path.
"""
from __future__ import annotations
from dataclasses import asdict, replace
import json
import aiosqlite
import database
from runtime.charge.evidence.reviewed_budget_plan import (
    scope_limits_from_document,phase_limits_from_document,
)
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,BudgetPlan,ElapsedBounds,
    ExposureReservation,OffSettlement,BudgetLedger,ProgramRetirement,
    reserve_exposure,settle_exposure,retire_program,BudgetHalt,halt_program,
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


def _initial(payload):
    d=json.loads(payload)
    expected={"plan","origin","initial_off_reference","entries","invalid_reason","retirement"}
    if set(d) not in (expected,expected|{"reviewed"},expected|{"reviewed","halt"}) or d["entries"] or d["invalid_reason"] is not None or d["retirement"] is not None or d.get("halt") is not None:
        raise ValueError("invalid ledger origin")
    plan=d["plan"]
    from runtime.discharge.mixed_plan import decode_mixed
    return BudgetLedger(
        BudgetPlan(BudgetIdentity(**plan["identity"]),scope_limits_from_document(plan["program"]),
                   tuple(phase_limits_from_document(p) for p in plan["phases"]),
                   mixed=decode_mixed(plan.get("mixed"))),
        ElapsedBounds(**d["origin"]),d["initial_off_reference"],reviewed=d.get("reviewed",False))


def _reservation(payload):
    d=json.loads(payload)
    d["at"]=ElapsedBounds(**d["at"])
    return ExposureReservation(**d)


def _settlement(payload):
    d=json.loads(payload)
    if d["at"] is not None:
        d["at"]=ElapsedBounds(**d["at"])
    if d.get("dual") is not None:
        from runtime.discharge.mixed_plan import DualOff
        d["dual"]=DualOff(**d["dual"])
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
            from runtime.discharge.mixed_plan import reserve_persisted
            ledger=reserve_persisted(ledger,_reservation(payload))
        elif ledger is not None and index>0 and event=="SETTLE":
            from runtime.discharge.mixed_plan import settle_persisted
            ledger=settle_persisted(ledger,_settlement(payload))
        elif ledger is not None and index>0 and event=="HALT":
            ledger=halt_program(ledger,BudgetHalt(**json.loads(payload)))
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


async def _insert_initial(db, ledger: BudgetLedger):
    if ledger.entries or ledger.invalid_reason is not None or ledger.retirement is not None or ledger.halt is not None:
        raise ValueError("only a new pre-exposure ledger can be created")
    identity=ledger.plan.identity
    async with db.execute(f"""SELECT r.session_id FROM {_TABLE} r
         WHERE r.battery_id=? AND r.revision=(SELECT MAX(s.revision) FROM {_TABLE} s
         WHERE s.session_id=r.session_id) AND r.event!='RETIRE' LIMIT 1""",
         (identity.battery_id,)) as cursor:
        if await cursor.fetchone() is not None:
            raise ValueError("previous battery budget not retired")
    await db.execute(f"INSERT INTO {_TABLE}(session_id,revision,battery_id,review_id,event,payload) VALUES (?,0,?,?,'BEGIN',?)",
                     (identity.session_id,identity.battery_id,identity.review_id,_encode(ledger)))


async def create_budget(ledger: BudgetLedger):
    """Low-level journal primitive. No review check or physical admission."""
    if ledger.reviewed:
        raise ValueError("reviewed ledger requires current binding")
    async with aiosqlite.connect(database.DB_PATH) as db:
        await _begin(db)
        await _insert_initial(db,ledger)
        await db.commit()
    return 0,ledger


async def _require_current_binding(db, plan, session_review, selected_recipe, selected_native):
    from application.recovery_budget_binding import check_budget_binding
    checked=await check_budget_binding(plan,session_review=session_review,
                   selected_recipe=selected_recipe,selected_native=selected_native,db=db)
    if not checked.valid:
        raise ValueError(checked.reason)


async def create_reviewed_budget(ledger: BudgetLedger, *, session_review, selected_recipe, selected_native=None):
    """Record only the exact current reviewed plan, atomically with registry read.

    No physical timing proof or ON grant; the execution owner still owns those.
    """
    async with aiosqlite.connect(database.DB_PATH) as db:
        await _begin(db)
        await _require_current_binding(db,ledger.plan,session_review,selected_recipe,selected_native)
        ledger=replace(ledger,reviewed=True)
        await _insert_initial(db,ledger)
        await db.commit()
    return 0,ledger


async def read_budget(identity: BudgetIdentity):
    async with aiosqlite.connect(database.DB_PATH) as db:
        await db.execute(_SCHEMA)
        return await _read(db,identity)


async def _advance(identity,expected_revision,event,value, *, binding=None):
    if type(expected_revision) is not int or expected_revision<0:
        raise ValueError("expected revision required")
    async with aiosqlite.connect(database.DB_PATH) as db:
        await _begin(db)
        revision,ledger=await _read(db,identity)
        if revision!=expected_revision:
            raise ValueError("budget revision conflict; reconcile, never resend")
        if event=="RESERVE":
            if ledger.reviewed != (binding is not None):
                raise ValueError("reservation must preserve reviewed ledger mode")
            if binding is not None:
                # Native BEGIN is provenance only. Until the independent
                # through-OFF/Storage/clock owner is accepted, it can NEVER
                # spend a numerical exposure via the step-specific pathway.
                if binding[2] is not None:
                    raise ValueError("native_budget_physical_reservation_not_executable")
                await _require_current_binding(db,ledger.plan,*binding)
                from application.recovery_budget_binding import validate_reviewed_step_reservation
                validate_reviewed_step_reservation(ledger,value,binding[1])
            from runtime.discharge.mixed_plan import reserve_persisted
            updated=reserve_persisted(ledger,value)
        elif event=="SETTLE":
            from runtime.discharge.mixed_plan import settle_persisted
            updated=settle_persisted(ledger,value)
        elif event=="HALT":
            updated=halt_program(ledger,value)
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


async def reserve_reviewed_budget(identity,expected_revision,proposal: ExposureReservation, *,
                                  session_review,selected_recipe,selected_native=None):
    """Same journal revision transaction; superseded review cannot reserve."""
    return await _advance(identity,expected_revision,"RESERVE",proposal,
                          binding=(session_review,selected_recipe,selected_native))


async def settle_budget(identity,expected_revision,settlement: OffSettlement):
    return await _advance(identity,expected_revision,"SETTLE",settlement)


async def retire_budget(identity,expected_revision,retirement: ProgramRetirement):
    return await _advance(identity,expected_revision,"RETIRE",retirement)

async def halt_budget(identity,expected_revision,halt: BudgetHalt):
    return await _advance(identity,expected_revision,"HALT",halt)
